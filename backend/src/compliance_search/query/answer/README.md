# Embedding-Demo in der Konsole

Die Demo berechnet den Embedding-Vektor einer Frage und zeigt ihn in der Konsole an. Die Quellenangaben sind feste Beispiele. Die Demo führt keine Suche aus.

## Voraussetzungen

- Python `>= 3.12`
- `uv`
- ein gültiger `GATEWAY_KEY` für die Embedding-API
- die Abhängigkeiten des Backends

Die Abhängigkeiten können aus dem Verzeichnis `backend` synchronisiert werden:

```powershell
uv sync
```

Der API-Schlüssel wird über eine `.env`-Datei geladen. Im Repository liegt die Datei in der Regel unter:

```text
setup/.env
```

Sie sollte mindestens folgende Variable enthalten:

```text
GATEWAY_KEY=dein_api_schlüssel
```

Die `.env`-Datei enthält vertrauliche Zugangsdaten und darf nicht committed werden.

## Anfrage aus der Konsole starten

Aus dem Verzeichnis `backend` kann der Konsolenablauf mit folgendem Befehl gestartet werden:

```powershell
uv run --env-file "../setup/.env" python -m compliance_search.query.answer.embedding_demo
```

Falls die relative Pfadangabe in der lokalen Umgebung nicht funktioniert, kann ein absoluter Pfad verwendet werden:

```powershell
uv run --env-file "C:/Users/<Benutzername>/source/repos/<Repository>/setup/.env" python -m compliance_search.query.answer.embedding_demo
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

Die Verarbeitung besteht aktuell aus folgenden Schritten:

1. `retrieve_question()` in `question/question_retrieval.py` liest Sprache und Frage aus der Konsole.
2. Die Eingabe wird bereinigt. Ein abschließendes Fragezeichen wird entfernt.
3. Die Frage wird als `AskRequest` aus `models.py` zurückgegeben. Dadurch wird die Frage als nichtleerer String validiert.
4. `answer_from_terminal()` in `query/answer/embedding_demo.py` übernimmt die Frage aus dem `AskRequest`.
5. `answer_question(question)` erstellt einen Embedding-Client.
6. `create_embedding(...)` sendet die Frage an die Embedding-API.
7. Die API liefert einen Vektor mit 1024 Gleitkommawerten zurück.
8. Der Vektor wird aktuell in einem `AskResponse` ausgegeben.

Vereinfacht sieht der Ablauf so aus:

```text
Konsole
  -> retrieve_question()
  -> (Sprache, AskRequest)
  -> answer_from_terminal()
  -> answer_question(request.question)
  -> create_embedding(...)
  -> AskResponse
```

## Rückgabewerte

`retrieve_question()` liefert ein Tupel zurück:

```python
language, request = retrieve_question()
```

Dabei gilt:

```python
language        # "DE" oder "EN"
request.question  # eigentliche Frage als String
```

Das Ergebnis von `answer_from_terminal()` ist ebenfalls ein Tupel:

```python
language, response = answer_from_terminal()
```

`response` ist ein `AskResponse` mit diesen Feldern:

```python
response.answer       # Text mit dem erzeugten Embedding
response.citations    # aktuell noch Beispielzitat
response.retrieved    # aktuell noch Beispielpassage
```

Die aktuelle Ausgabe enthält den Embedding-Vektor und dessen Dimension:

```text
Answer: Embedding für die Frage wurde erstellt und lautet [0.0123, -0.0841, ...] (1024 Dimensionen).
```

## Weiterverarbeitung in Python

Die Terminal-Abfrage kann auch aus einem anderen Python-Modul verwendet werden:

```python
from compliance_search.query.answer.embedding_demo import answer_from_terminal

language, response = answer_from_terminal()

print(language)
print(response.answer)
```

Wenn die Frage bereits vorliegt, kann die Terminal-Abfrage übersprungen werden:

```python
from compliance_search.query.answer.embedding_demo import answer_question

response = answer_question("Welche Anforderungen gelten für TLPT?")
print(response.answer)
```

## Abgrenzung zur API

Die Route [POST /ask](../../api/app.py) verwendet weiterhin den [Platzhalter](placeholder.py).
Die [Embedding-Demo](embedding_demo.py) lässt sich unabhängig davon ausführen.
Für eine Antwort mit echten Quellen fehlen noch die Suche nach passenden Textstellen,
die Antwortgenerierung und die Zuordnung der Zitate.
