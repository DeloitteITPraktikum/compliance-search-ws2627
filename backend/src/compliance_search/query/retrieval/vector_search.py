"""Vektorsuche über pgvector in Supabase.

Zu einem Embedding-Vektor werden die IDs der ähnlichsten Chunks aus der Tabelle
``chunks`` gesucht. Die eigentliche Suche macht die SQL-Funktion ``match_chunks``
in Supabase, hier wird sie nur über die REST-API aufgerufen.

Zum Ausprobieren mit einer Frage:

    uv run --env-file setup/.env --project backend python backend/src/compliance_search/query/retrieval/vector_search.py "Deine Frage"
"""
import sys
from typing import Sequence

import requests

from compliance_search.clients.clients_config import load_database_api_settings
from compliance_search.clients.openai.embedding_api import create_embeddings
from compliance_search.clients.openai.general_openai_api import create_openai_client
from compliance_search.clients.rest.database_api import create_database_session
from compliance_search.clients.rest.general_rest_api import send_api_request

# Name der SQL-Funktion in Supabase, falls die umbenannt wird nur hier ändern
MATCH_FUNCTION = "match_chunks"

# wie viele Chunks wir höchstens zurückhaben wollen
MATCH_COUNT = 5
# Mindestähnlichkeit, alles darunter fliegt raus (1.0 wäre exakt gleich)
MIN_SIMILARITY = 0.7
# wie viele Sekunden wir höchstens auf Supabase warten
TIMEOUT_SECONDS = 30


def search_similar_chunks(
    session: requests.Session,
    supabaseUrl: str,
    embedding: Sequence[float],
) -> list[str]:
    """Gibt die chunk_ids der Chunks zurück, die am besten zum Embedding passen.

    Der ähnlichste Chunk steht ganz vorne.

    Args:
        session: Angemeldete Supabase-Session (create_database_session).
        supabaseUrl: Adresse des Supabase-Projekts.
        embedding: Der Vektor, zu dem ähnliche Chunks gesucht werden.

    Returns:
        Die chunk_ids der Treffer, sortiert nach Ähnlichkeit.

    Raises:
        ValueError: Wenn das Embedding leer ist.
        requests.RequestException: Wenn die Anfrage an Supabase fehlschlägt.
    """
    # prüfen ob überhaupt ein Vektor übergeben wurde
    if not embedding:
        raise ValueError("embedding must not be empty.")

    # SQL-Funktion aufrufen, Supabase stellt sie unter /rest/v1/rpc/<name> bereit
    response = send_api_request(
        session,
        "POST",
        f"{supabaseUrl.rstrip('/')}/rest/v1/rpc/{MATCH_FUNCTION}",
       jsonData={
            "query_embedding": list(embedding),
            "match_count": MATCH_COUNT,
            "min_similarity": MIN_SIMILARITY,
        },
        timeout=TIMEOUT_SECONDS,
    )

    # Antwort sieht so aus: [{"chunk_id": "...", "similarity": 0.91}, ...]
    rows = response.json() if response.content else []
    # daraus nehmen wir nur die chunk_ids und geben sie als Liste zurück
    return [str(row["chunk_id"]) for row in rows]


def main() -> int:
    # TODO: Nur zum Ausprobieren. Später kommt die Frage vom Backend-Endpunkt
    # (Frontend), nicht aus der Kommandozeile; dann kann main() weg.
    # die Frage kommt als Text hinter dem Befehl
    if len(sys.argv) < 2:
        print('Usage: vector_search.py "Deine Frage"')
        return 1
    question = " ".join(sys.argv[1:])

    # Zugangsdaten für Supabase aus der .env laden
    settings = load_database_api_settings()

    # aus der Frage ein Embedding machen, genauso wie bei den Chunks
    embedding = create_embeddings(create_openai_client(), [question])[0]

    # bei Supabase anmelden, genauso wie in store_chunks.py
    session = create_database_session(settings.supabaseApiKey)

    # Vektorsuche ausführen und die gefundenen chunk_ids ausgeben
    chunkIds = search_similar_chunks(session, settings.supabaseUrl, embedding)
    print(f"Found {len(chunkIds)} chunks:")
    for chunkId in chunkIds:
        print(chunkId)
    return 0


if __name__ == "__main__":
    sys.exit(main())
