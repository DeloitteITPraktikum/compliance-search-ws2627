# Backend: Konsolenanfragen

Dieses Dokument beschreibt, wie eine Frage über die Konsole eingegeben und anschließend im Backend beantwortet wird.

## Voraussetzungen

- Python `>= 3.12`
- `uv`
- `GATEWAY_KEY` für Embedding und LLM
- `SUPABASE_URL` und `SUPABASE_API_KEY` für die Chunk-Suche
- die Abhängigkeiten des Backends

Die Abhängigkeiten können aus dem Verzeichnis `backend` synchronisiert werden:

```powershell
uv sync
```

Die Zugangsdaten werden über eine `.env`-Datei geladen. Im Repository liegt die Datei unter:

```text
setup/.env
```

Sie sollte mindestens diese Variablen enthalten:

```text
GATEWAY_KEY=dein_api_schlüssel
SUPABASE_URL=https://dein-projekt.supabase.co
SUPABASE_API_KEY=dein_supabase_schlüssel
```

Die `.env`-Datei enthält vertrauliche Zugangsdaten und darf nicht committed werden.

## Anfrage aus der Konsole starten

Aus dem Verzeichnis `backend` kann der Ablauf mit folgendem Befehl gestartet werden:

```powershell
uv run --env-file "../setup/.env" python -m compliance_search.query.answer.firstanswer
```

Falls die relative Pfadangabe in der lokalen Umgebung nicht funktioniert, kann ein absoluter Pfad verwendet werden:

```powershell
uv run --env-file "C:/Users/<Benutzername>/source/repos/<Repository>/setup/.env" python -m compliance_search.query.answer.firstanswer
```

Danach fragt das Programm zunächst nach der Sprache:

```text
Select language [DE/EN]:
```

Anschließend wird abhängig von der Auswahl die Frage abgefragt:

```text
Bitte stellen Sie Ihre Frage:
```

oder:

```text
Please enter your question:
```

Ein Beispiel:

```text
Select language [DE/EN]: DE
Bitte stellen Sie Ihre Frage: Wie oft muss ein TLPT durchgeführt werden?
```

## Ablauf der Verarbeitung

1. `retrieve_question()` in `question/question_retrieval.py` liest Sprache und Frage aus der Konsole.
2. Die Eingabe wird bereinigt. Ein abschließendes Fragezeichen wird entfernt.
3. Die Frage wird als `AskRequest` aus `models.py` zurückgegeben. Dadurch wird die Frage als nichtleerer String validiert.
4. `answer_from_terminal()` in `query/answer/firstanswer.py` übergibt die Frage an `answer_question()`.
5. `answer_question()` in `query/answer/answer_pipeline.py`:
   1. erstellt das Embedding der Frage (`createEmbedding`),
   2. sucht die ähnlichsten Chunk-IDs in Supabase (`searchSimilarChunks`),
   3. lädt die Chunks zu diesen IDs aus der Tabelle `chunks` (`loadChunksByIds`),
   4. baut den System-Prompt, die nummerierten Passagen und die Frage (`buildMessages`),
   5. sendet die Nachrichten an das LLM (`sendMessages`),
   6. wandelt die JSON-Antwort des LLM in einen `AskResponse` um (`parseAnswer`).
6. `print_response()` gibt Antwort, Quellen und gefundene Passagen aus.

Vereinfacht:

```text
Konsole
  -> retrieve_question()
  -> (Sprache, AskRequest)
  -> answer_from_terminal()
  -> answer_question(question)
       -> createEmbedding
       -> searchSimilarChunks
       -> loadChunksByIds
       -> buildMessages -> sendMessages (LLM)
       -> parseAnswer
  -> AskResponse
  -> print_response()
```

## Rückgabewerte

```python
language, response = answer_from_terminal()
```

`response` ist ein `AskResponse`:

```python
response.answer       # Antworttext, Verweise als [n]
response.citations    # Quellen: document_id, version, article, page, quote
response.retrieved    # gefundene Passagen, bester Treffer zuerst
```

Passagennummern, die das LLM nicht korrekt angibt, werden verworfen.

## Weiterverarbeitung in Python

Wenn die Frage bereits vorliegt, kann die Konsole übersprungen werden:

```python
from compliance_search.query.answer.answer_pipeline import answer_question

response = answer_question("Wie oft muss ein TLPT durchgeführt werden?")
print(response.answer)
```

Die Funktion verwendet kein `input()` und kann daher auch vom HTTP-Endpunkt genutzt werden.

## Aktueller Entwicklungsstand

- Der Durchlauf ist vollständig verdrahtet: Embedding, Suche, Prompt, LLM und Quellen.
- `POST /ask` in `api/app.py` nutzt weiterhin den Platzhalter in `query/answer/placeholder.py`. Für die Anbindung muss der Import auf `answer_pipeline.answer_question` geändert werden.
- `retrieved` enthält die Treffer der Suche (`MATCH_COUNT` in `query/retrieval/vector_search.py`, aktuell 5). Das Handbuch nennt 10.
