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

1. [answer_question](answer_pipeline.py) erstellt ein Embedding der Frage.
2. [retrieve_passages](../retrieval/vector_search.py) lädt bis zu zehn Treffer in
   absteigender Ähnlichkeit. Es gibt keine zusätzliche Mindestähnlichkeit.
3. [build_messages](../retrieval/prompt_builder.py) nummeriert die Passagen und
   übergibt sie mit der Frage an das Sprachmodell.
4. [parse_answer](answer_pipeline.py) prüft Quellen, wörtliche Zitate und Verweise.
   Eine ungültige Antwort wird verworfen.

`[1]` bezeichnet den ersten Eintrag in `citations`.
`retrieved` enthält nur die ursprünglichen Suchtreffer.
