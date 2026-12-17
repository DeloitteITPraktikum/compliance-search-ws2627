# Fragen beantworten

Die Konsole und [POST /ask](../../api/app.py) rufen dieselbe Funktion
[answer_question](answer_pipeline.py) auf. Eine Anfrage nutzt das Modell-Gateway
und liest den Suchindex in Supabase.

## Lokal starten

Wechsle ins Verzeichnis `backend`. Verwende eine lokale Umgebungsdatei mit
`GATEWAY_KEY` und `SUPABASE_API_KEY`. Service-URLs und weitere Backend-Defaults
stehen in [backend_config.py](../../backend_config.py).
Die [Vorlage](../../../../../setup/.env.example) enthält auch Einstellungen für Setup und Grader.
Wenn die Schlüssel in `backend/.env` liegen, ersetze `../setup/.env` durch `.env`.

```sh
uv sync
uv run --env-file ../setup/.env python -m compliance_search.query.answer.firstanswer
uv run --env-file ../setup/.env uvicorn compliance_search.api.app:app --port 8000
```

Der erste Aufruf nach der Installation fragt nach der Sprache für den Eingabedialog
und dann nach der Frage. Der zweite startet den HTTP-Server. Die Sprache der Frage
bestimmt die Antwortsprache. Die Suche berücksichtigt beide Dokumentensprachen.

## Ablauf

1. [answer_question](answer_pipeline.py) erstellt ein Embedding der Frage.
2. [retrieve_passages](../retrieval/vector_search.py) lädt bis zu zehn Treffer in
   absteigender Ähnlichkeit. Es gibt keine zusätzliche Mindestähnlichkeit.
3. [build_messages](../retrieval/prompt_builder.py) nummeriert die Passagen und
   übergibt sie mit der Frage an das Sprachmodell.
4. [parse_answer](answer_pipeline.py) prüft Quellen, wörtliche Zitate und Verweise.
   Eine ungültige Antwort wird verworfen. Die API liefert dann HTTP 500, ohne
   das Modell erneut um eine Antwort zu bitten.

`[1]` bezeichnet den ersten Eintrag in `citations`. `page_start` und `page_end` geben
die erste und letzte PDF-Seite der Passage an. Die Konsole zeigt z. B. „S. 45–46“.
Bei einseitigen Passagen sind beide Werte gleich. Die Konsole zeigt dann z. B. „S. 46“.
`retrieved` enthält nur die ursprünglichen Suchtreffer. Weitere Details stehen in
der [API-Referenz](../../../../../docs/reference/ask.md).
