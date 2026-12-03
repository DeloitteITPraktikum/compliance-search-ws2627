"""Vektorsuche über pgvector in Supabase.

Zu einem Embedding-Vektor werden die IDs der ähnlichsten Chunks aus der Tabelle
``chunks`` gesucht. Die eigentliche Suche macht die SQL-Funktion ``match_chunks``
in Supabase, hier wird sie nur über die REST-API aufgerufen.

Zum Ausprobieren mit einer Frage:

    uv run --env-file setup/.env --project backend python backend/src/compliance_search/retrieval/vector_search.py "Deine Frage"

Braucht SUPABASE_URL und SUPABASE_API_KEY (Datenbank), für das Ausprobieren
zusätzlich GATEWAY_KEY (Embeddings).

Optional in setup/.env, sonst gelten die Standardwerte:
    VECTOR_SEARCH_MATCH_COUNT     maximale Anzahl Treffer (Standard: 5)
    VECTOR_SEARCH_MIN_SIMILARITY  Mindestähnlichkeit (Standard: 0.7)
"""
import os
import sys
from dataclasses import dataclass
from typing import Sequence

import requests

from compliance_search.clients.clients_config import loadDatabaseApiSettings
from compliance_search.clients.openai.embedding_api import createEmbeddings
from compliance_search.clients.openai.general_openai_api import createOpenAIClient
from compliance_search.clients.rest.general_rest_api import sendApiRequest, startSession

# Name der SQL-Funktion in Supabase, falls die umbenannt wird nur hier ändern
MATCH_FUNCTION = "match_chunks"

# Standardwerte, falls in der .env nichts eingetragen ist
DEFAULT_MATCH_COUNT = 5
DEFAULT_MIN_SIMILARITY = 0.7


# frozen=True heißt: die Werte können nachträglich nicht mehr geändert werden
@dataclass(frozen=True)
class VectorSearchSettings:
    # wie viele Chunks wir höchstens zurückhaben wollen
    matchCount: int = DEFAULT_MATCH_COUNT
    # Mindestähnlichkeit, alles darunter fliegt raus (1.0 wäre exakt gleich)
    minSimilarity: float = DEFAULT_MIN_SIMILARITY


def loadVectorSearchSettings() -> VectorSearchSettings:
    """Liest Trefferanzahl und Mindestähnlichkeit aus den Umgebungsvariablen.

    Returns:
        Die Einstellungen, mit Standardwerten für alles, was nicht gesetzt ist.
    """
    # neue Einstellungen mit den Werten aus der .env zurückgeben
    return VectorSearchSettings(
        # Trefferanzahl lesen, sonst Standardwert nehmen, und in eine ganze Zahl umwandeln
        matchCount=int(os.getenv("VECTOR_SEARCH_MATCH_COUNT", DEFAULT_MATCH_COUNT)),
        # Mindestähnlichkeit lesen, sonst Standardwert nehmen, und in eine Kommazahl umwandeln
        minSimilarity=float(os.getenv("VECTOR_SEARCH_MIN_SIMILARITY", DEFAULT_MIN_SIMILARITY)),
    )


def searchSimilarChunks(
    session: requests.Session,
    supabaseUrl: str,
    embedding: Sequence[float],
    *,
    matchCount: int | None = None,
    minSimilarity: float | None = None,
    timeout: int = 30,
) -> list[str]:
    """Gibt die chunk_ids der Chunks zurück, die am besten zum Embedding passen.

    Der ähnlichste Chunk steht ganz vorne. matchCount und minSimilarity können
    direkt mitgegeben werden, sonst gelten die Werte aus der .env.

    Args:
        session: Angemeldete Supabase-Session (startSession).
        supabaseUrl: Adresse des Supabase-Projekts.
        embedding: Der Vektor, zu dem ähnliche Chunks gesucht werden.
        matchCount: Optional, maximale Anzahl Treffer für diesen Aufruf.
        minSimilarity: Optional, Mindestähnlichkeit für diesen Aufruf.
        timeout: Wie viele Sekunden höchstens auf Supabase gewartet wird.

    Returns:
        Die chunk_ids der Treffer, sortiert nach Ähnlichkeit.

    Raises:
        ValueError: Wenn das Embedding leer ist oder die Einstellungen ungültig sind.
        requests.RequestException: Wenn die Anfrage an Supabase fehlschlägt.
    """
    # Einstellungen aus der .env laden
    settings = loadVectorSearchSettings()
    # Trefferanzahl vom Aufruf nehmen, falls angegeben, sonst die aus der .env
    count = settings.matchCount if matchCount is None else matchCount
    # genauso für die Mindestähnlichkeit
    threshold = settings.minSimilarity if minSimilarity is None else minSimilarity

    # prüfen ob überhaupt ein Vektor übergeben wurde
    if not embedding:
        raise ValueError("embedding must not be empty.")
    # prüfen ob wir mindestens einen Treffer wollen
    if count < 1:
        raise ValueError("matchCount must be at least 1.")
    # prüfen ob die Mindestähnlichkeit zwischen -1 und 1 liegt (mehr geht bei Cosinus nicht)
    if not -1.0 <= threshold <= 1.0:
        raise ValueError("minSimilarity must be between -1 and 1.")

    # SQL-Funktion aufrufen, Supabase stellt sie unter /rest/v1/rpc/<name> bereit
    response = sendApiRequest(
        session,
        "POST",
        # vollständige Adresse der Funktion zusammenbauen
        f"{supabaseUrl.rstrip('/')}/rest/v1/rpc/{MATCH_FUNCTION}",
        # die Parameter der SQL-Funktion, die Namen müssen genau gleich sein wie dort
        jsonData={
            # der Suchvektor als normale Liste
            "query_embedding": list(embedding),
            # wie viele Treffer wir maximal wollen
            "match_count": count,
            # wie ähnlich ein Treffer mindestens sein muss
            "min_similarity": threshold,
        },
        # nicht länger als timeout Sekunden warten
        timeout=timeout,
    )

    # Antwort sieht so aus: [{"chunk_id": "...", "similarity": 0.91}, ...]
    rows = response.json() if response.content else []
    # daraus nehmen wir nur die chunk_ids und geben sie als Liste zurück
    return [str(row["chunk_id"]) for row in rows]


def main() -> int:
    # die Frage kommt als Text hinter dem Befehl
    if len(sys.argv) < 2:
        print('Usage: vector_search.py "Deine Frage"')
        return 1
    question = " ".join(sys.argv[1:])

    # Zugangsdaten für Supabase aus der .env laden
    settings = loadDatabaseApiSettings()
    if not settings.supabaseUrl or not settings.supabaseApiKey:
        print("SUPABASE_URL or SUPABASE_API_KEY is missing. Add both to setup/.env.")
        return 1

    # aus der Frage ein Embedding machen, genauso wie bei den Chunks
    embedding = createEmbeddings(createOpenAIClient(), [question])[0]

    # bei Supabase anmelden, genauso wie in store_chunks.py
    session = startSession(settings.supabaseApiKey, headers={"apikey": settings.supabaseApiKey})

    # Vektorsuche ausführen und die gefundenen chunk_ids ausgeben
    chunkIds = searchSimilarChunks(session, settings.supabaseUrl, embedding)
    print(f"Found {len(chunkIds)} chunks:")
    for chunkId in chunkIds:
        print(chunkId)
    return 0


if __name__ == "__main__":
    sys.exit(main())
