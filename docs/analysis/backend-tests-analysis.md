# Analyse der bestehenden Backend-Tests

Stand: 11.12.2026, Branch `DEL-119-test-conventions`. Grundlage für DEL-119 (AC 1).

## Überblick

- 16 Testdateien in `backend/tests/`, 153 Testfunktionen
- Mit `parametrize` sammelt pytest 204 Testfälle
- Lokaler Lauf (`uv run pytest`): 185 bestanden, 19 übersprungen
- Alle 19 übersprungenen Tests brauchen Docling-Ausgaben aus `out/`, die nicht im Repo liegen
- Die Tests laufen nicht automatisch, `ci.yml` ist noch ein Platzhalter (DEL-31)

## Pro Datei

| Datei | Tests | Fixture | monkeypatch | Mock/patch | Skip | Satz oben |
|---|---|---|---|---|---|---|
| test_ask.py | 5 | ja | ja | – | – | ja |
| test_check_chunks.py | 2 | – | – | – | – | – |
| test_chunking_trace.py | 6 | – | – | – | – | – |
| test_circular_chunking.py | 13 | – | – | – | ja | ja |
| test_clients_config.py | 16 | – | ja | ja | – | – |
| test_docling_parser_headings.py | 2 | – | ja | – | – | ja |
| test_download.py | 5 | – | ja | – | ja | – |
| test_general_openai_api.py | 5 | – | ja | ja | – | – |
| test_general_rest_api.py | 7 | – | ja | ja | – | – |
| test_guideline_chunking.py | 15 | – | – | – | ja | – |
| test_implementing_reg_chunking.py | 25 | – | – | – | ja | – |
| test_pipeline_main.py | 6 | – | ja | – | ja | ja |
| test_regulation_chunking.py | 21 | – | – | – | ja | – |
| test_store_chunks.py | 9 | – | ja | – | – | – |
| test_vector_search.py | 4 | ja | ja | ja | – | – |
| test_verify_viewer.py | 12 | – | ja | – | – | – |

## Was gut läuft

- Testnamen beschreiben das Verhalten, z. B. `test_new_document_stores_all_its_chunks`
- Externe Dienste (LLM, Datenbank, Document API) werden durch Attrappen ersetzt, kein Test kostet Geld
- Fehlerfälle werden mitgetestet, nicht nur der Normalfall
- Tests, denen lokale Dateien fehlen, werden mit Begründung übersprungen (`skipif` oder `pytest.skip()`), `pytest -rs` zeigt den Grund

## Unterschiede

1. **Attrappen auf drei Arten:** als Fixture (2 Dateien), über Hilfsfunktionen wie `useFakes` (z. B. `test_store_chunks.py`) oder direkt im Test mit `monkeypatch`, `Mock` oder `patch`.
2. **Namensstil gemischt:** 3 Testdateien haben Hilfsfunktionen in camelCase (`makeChunk`, `useFakes`). Im Code unter `src/` sind 138 Funktionen in snake_case und 54 in camelCase.
3. **Beschreibung oben fehlt oft:** Nur 5 von 16 Dateien sagen in einem Satz, was sie testen.
4. **Überspringen auf zwei Arten:** `@pytest.mark.skipif` und `pytest.skip()` im Test. Beides funktioniert, es ist nur ein Stilunterschied.
5. **Kein Mindestumfang:** Manche Module haben über 20 Tests, andere 2. Es gibt keine Regel, was mindestens getestet werden muss.
6. **Keine gemeinsamen Fixtures:** Es gibt keine `conftest.py`, gleiche Attrappen werden pro Datei neu gebaut.

## Folgen für den Vorschlag

Die Unterschiede 1–4 regelt die Anleitung [Write backend tests](../how-to/write-backend-tests.md). Punkt 5 klären die Teststufen (Nahla) und die Abstimmung im Workshop. Ob es eine gemeinsame `conftest.py` geben soll (Punkt 6), entscheiden wir, wenn Attrappen wirklich in mehreren Dateien gleich gebraucht werden.
 