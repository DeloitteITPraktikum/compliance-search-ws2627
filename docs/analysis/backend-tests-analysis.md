# Analyse der bestehenden Backend-Tests

Stand: 17.12.2026, Branch `DEL-119-test-conventions` auf dem Stand von `main`. Grundlage für DEL-119 (AC 1).

## Überblick

- 22 Testdateien in `backend/tests/`, 246 Testfunktionen
- Mit `parametrize` sammelt pytest 397 Testfälle
- Lokaler Lauf (`uv run pytest`): 378 bestanden, 19 übersprungen
- Alle 19 übersprungenen Tests brauchen Docling-Ausgaben aus `out/`, die nicht im Repo liegen
- Code Coverage (Messung von Nahla für den Workshop): 86 %
- Die Tests laufen nicht automatisch, `ci.yml` ist noch ein Platzhalter (DEL-31)

## Pro Datei

| Datei | Tests | Fixture | monkeypatch | Mock/patch | Skip | Satz oben |
|---|---|---|---|---|---|---|
| test_answer_pipeline.py | 12 | – | – | – | – | ja |
| test_ask.py | 6 | ja | ja | ja | – | ja |
| test_check_chunks.py | 2 | – | – | – | – | – |
| test_chunking_trace.py | 8 | – | ja | – | – | – |
| test_circular_chunking.py | 13 | – | – | – | ja | ja |
| test_clients_config.py | 21 | – | ja | ja | – | – |
| test_del115_rest_retries.py | 3 | ja | ja | ja | – | – |
| test_docling_parser_headings.py | 2 | – | ja | – | – | ja |
| test_download.py | 6 | – | ja | – | – | – |
| test_general_openai_api.py | 5 | – | ja | ja | – | – |
| test_general_rest_api.py | 15 | – | ja | ja | – | – |
| test_guideline_chunking.py | 16 | – | – | – | ja | – |
| test_implementing_reg_chunking.py | 30 | – | – | – | ja | – |
| test_pipeline_main.py | 17 | ja | ja | ja | – | ja |
| test_prompt_builder.py | 10 | – | – | ja | – | – |
| test_regulation_chunking.py | 22 | – | – | – | ja | – |
| test_source_routes.py | 5 | ja | ja | ja | – | ja |
| test_store_chunks.py | 17 | – | ja | ja | – | – |
| test_sync_fingerprint.py | 2 | – | ja | ja | – | – |
| test_update_chunks.py | 16 | ja | ja | ja | – | – |
| test_vector_search.py | 6 | ja | ja | ja | – | – |
| test_verify_viewer.py | 12 | – | ja | – | – | – |

## Was gut läuft

- Testnamen beschreiben das Verhalten, z. B. `test_new_document_stores_all_its_chunks`
- Externe Dienste (LLM, Datenbank, Document API) werden durch Attrappen ersetzt, kein Test kostet Geld
- Fehlerfälle werden mitgetestet, nicht nur der Normalfall
- Tests, denen lokale Dateien fehlen, werden mit Begründung übersprungen (`skipif` oder `pytest.skip()`), `pytest -rs` zeigt den Grund
- Alle Funktionen in `src/` und `tests/` sind in snake_case benannt

## Unterschiede

1. **Attrappen auf drei Arten:** als Fixture (6 Dateien), über Hilfsfunktionen wie `use_fakes` (z. B. `test_store_chunks.py`) oder direkt im Test mit `monkeypatch`, `Mock` oder `patch`.
2. **Beschreibung oben fehlt oft:** Nur 6 von 22 Dateien sagen in einem Satz, was sie testen.
3. **Überspringen auf zwei Arten:** `@pytest.mark.skipif` (1 Datei) und `pytest.skip()` im Test (3 Dateien). Beides funktioniert, es ist nur ein Stilunterschied.
4. **Kein Mindestumfang:** Manche Module haben 30 Tests, andere 2. Es gibt keine Regel, was mindestens getestet werden muss.
5. **Keine gemeinsamen Fixtures:** Es gibt keine `conftest.py`, gleiche Attrappen werden pro Datei neu gebaut.

## Beschlüsse aus dem Workshop (17.12.2026)

| Thema | Beschluss |
|---|---|
| Attrappen | Über eine Fixture mit `monkeypatch` |
| Echtes LLM | Erlaubt, aber nur in gekennzeichneten Tests (`@pytest.mark.llm`), die nur bei gezieltem Start laufen |
| Teststufen | Unit- und Integrationstests sind Pflicht, End-to-End-Tests nicht |
| Ausreichend getestet | Tests folgen dem Schema, decken Normal- und Fehlerfälle ab, alle bestehenden Tests bestehen weiter |
| Code Coverage | Mindestens 85 %, gemessen bei Bedarf |
| Tests im Ticket | Tests entstehen im selben Ticket wie der Code, ein PR ohne Test braucht eine Begründung |
| Bestehende Tests | Werden nach den neuen Regeln umgebaut, aufgeteilt auf eigene Tickets |

## Folgen

Die Anleitung [Write a backend test](../how-to/write-backend-tests.md) regelt die Unterschiede 1–4 und setzt die Beschlüsse um. Die Messung der Coverage und die Kennzeichnung der LLM-Tests begründen eigene Decision Records. Für den Umbau der 22 bestehenden Testdateien gibt es eigene Tickets. Eine gemeinsame `conftest.py` (Punkt 5) legen wir dabei an, sobald dieselbe Attrappe in mehreren Dateien gebraucht wird.
