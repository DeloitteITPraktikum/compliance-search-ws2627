# Backend: Konsolenanfragen

Dieses Dokument beschreibt, wie eine Frage über die Konsole eingegeben und anschließend im Backend weiterverarbeitet wird.

## Voraussetzungen

- Python `>= 3.12`
- `uv`
- ein gültiger `GATEWAY_KEY` für die Embedding- und LLM-API
- ein gültiger `SUPABASE_API_KEY` für die Vektorsuche
- die Abhängigkeiten des Backends

Die Abhängigkeiten können aus dem Verzeichnis `backend` synchronisiert werden:

```powershell
uv sync
```

Die API-Schlüssel werden über eine `.env`-Datei geladen. Im Repository liegt die Datei in der Regel unter:

```text
setup/.env
```

Sie sollte mindestens folgende Variablen enthalten:

```text
GATEWAY_KEY=dein_api_schlüssel
SUPABASE_API_KEY=dein_supabase_api_schlüssel
```

Die `.env`-Datei enthält vertrauliche Zugangsdaten und darf nicht committed werden.

## Anfrage aus der Konsole starten

Aus dem Verzeichnis `backend` kann der Konsolenablauf mit folgendem Befehl gestartet werden:

```powershell
uv run --env-file "../setup/.env" python -m compliance_search.answer.firstanswer
```

Falls die relative Pfadangabe in der lokalen Umgebung nicht funktioniert, kann ein absoluter Pfad verwendet werden:

```powershell
uv run --env-file "C:/Users/<Benutzername>/source/repos/<Repository>/setup/.env" python -m compliance_search.answer.firstanswer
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
Bitte stellen Sie Ihre Frage: Welche Anforderungen gelten für TLPT?
```

## Ablauf der Verarbeitung

Die Verarbeitung einer Konsolenanfrage besteht aktuell aus folgenden Schritten:

1. `retrieve_question()` in `question/question_retrieval.py` liest Sprache und Frage aus der Konsole.
2. Die Eingabe wird bereinigt. Ein abschließendes Fragezeichen wird entfernt.
3. Die Frage wird als `AskRequest` aus `models.py` zurückgegeben. Dadurch wird die Frage als nichtleerer String validiert.
4. `answer_from_terminal()` in `answer/firstanswer.py` übernimmt die Frage aus dem `AskRequest`.
5. `answer_question(question)` erstellt einen OpenAI-Client.
6. `createEmbeddings(...)` erzeugt ein Embedding der Frage.
7. `searchSimilarChunks(...)` ermittelt relevante Dokumentpassagen anhand des Frage-Embeddings.
8. `loadChunksByIds(...)` lädt die gefundenen Dokumentpassagen.
9. `generate_answer(...)` übergibt die Frage und die gefundenen Passagen an das LLM zur Antwortgenerierung.
10. Die Quellenangaben, Zitate und Quellenreferenzen werden validiert.
11. Die generierte Antwort wird zusammen mit den Quellenangaben und den gefundenen Dokumentpassagen als `AskResponse` zurückgegeben.

Vereinfacht sieht der Ablauf so aus:

```text
Konsole
  -> retrieve_question()
  -> (Sprache, AskRequest)
  -> answer_from_terminal()
  -> answer_question(request.question)
  -> createEmbeddings(...)
  -> searchSimilarChunks(...)
  -> loadChunksByIds(...)
  -> generate_answer(...)
  -> Quellenvalidierung
  -> AskResponse
```

Der HTTP-Endpunkt `POST /ask` verwendet dieselbe Anfragepipeline ab `answer_question(question)`.

## Rückgabewerte

`retrieve_question()` liefert ein Tupel zurück:

```python
language, request = retrieve_question()
```

Dabei gilt:

```python
language          # "DE" or "EN"
request.question  # User question as a string
```

Das Ergebnis von `answer_from_terminal()` ist ebenfalls ein Tupel:

```python
language, response = answer_from_terminal()
```

`response` ist ein `AskResponse` mit diesen Feldern:

```python
response.answer       # Generated answer based on document passages
response.citations    # Validated citations and original quotes
response.retrieved    # Retrieved document passages
```

Wenn die Dokumentpassagen keine Antwort auf die Frage enthalten, wird eine definierte Ablehnungsantwort entsprechend der Sprache der Frage zurückgegeben.

Deutsch:

```text
Die Dokumente enthalten keine Informationen zu dieser Frage.
```

Englisch:

```text
The documents do not contain information on this question.
```

In diesem Fall bleibt die Liste `citations` leer. Die Liste `retrieved` enthält die gefundenen Dokumentpassagen, sofern welche vorhanden sind.

## Weiterverarbeitung in Python

Die Terminal-Abfrage kann auch aus einem anderen Python-Modul verwendet werden:

```python
from compliance_search.answer.firstanswer import answer_from_terminal

language, response = answer_from_terminal()

print(language)
print(response.answer)
```

Wenn die Frage bereits vorliegt, kann die Terminal-Abfrage übersprungen werden:

```python
from compliance_search.answer.firstanswer import answer_question

response = answer_question("Welche Anforderungen gelten für TLPT?")
print(response.answer)
```

Die Funktion `answer_question()` verwendet kein `input()`, sondern erhält die Frage als Parameter. Dadurch kann sie sowohl von einer Konsolenoberfläche als auch von einem HTTP-Endpunkt verwendet werden.

## Aktueller Entwicklungsstand

Die Anfragepipeline verbindet die Erstellung des Frage-Embeddings, die Vektorsuche und die LLM-basierte Antwortgenerierung.

Die Werte `citations` und `retrieved` in `firstanswer.py` werden anhand der tatsächlich gefundenen Dokumentpassagen erzeugt.

Die FastAPI-Anwendung verwendet die Anfragepipeline über folgenden Import in `api/app.py`:

```python
from compliance_search.answer.firstanswer import answer_question
```

Der Endpunkt `POST /ask` gibt die generierte Antwort zusammen mit den Quellenangaben und den gefundenen Dokumentpassagen zurück. Das bestehende Request- und Response-Format bleibt unverändert.

Ungültige Anfragen werden mit HTTP-Statuscode 422 beantwortet. Interne Verarbeitungsfehler werden mit HTTP-Statuscode 500 beantwortet.

Wenn die Dokumente keine Antwort enthalten, wird eine definierte Ablehnungsantwort mit HTTP-Statuscode 200 zurückgegeben.
