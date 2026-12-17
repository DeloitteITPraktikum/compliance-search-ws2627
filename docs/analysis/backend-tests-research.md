# Recherche: Gängige Vorgehensweisen für Tests mit pytest

DEL-119 · Grundlage für [Einen Backend-Test schreiben](../how-to/write-backend-tests.md)

Diese Recherche prüft, was die offizielle pytest- und Python-Dokumentation zu fünf Themen empfiehlt, und gleicht es mit unseren bestehenden Tests ab.

## 1. Ordnerstruktur

**Empfehlung:** Tests in einem eigenen Ordner außerhalb des eigentlichen Codes ablegen. Zusätzlich wird ein `src`-Layout empfohlen, bei dem der Code in einem Unterordner liegt (`src/paketname/`). Der Testordner heißt `tests`, nicht `test`.

**Bei uns:** Passt. Der Code liegt in `backend/src/compliance_search/`, die Tests in `backend/tests/`.

**Quellen:**
- pytest-Doku, „Good Integration Practices“: https://docs.pytest.org/goodpractices.html
- Microsoft Learn, „Pytest basics“: https://learn.microsoft.com/en-us/training/modules/test-python-with-pytest/2-pytest-basics

## 2. Namenskonventionen

**Empfehlung:** pytest findet nur Dateien, die `test_*.py` oder `*_test.py` heißen, und darin nur Funktionen, die mit `test` beginnen. Laut Python-Styleguide PEP 8 werden Funktionen in Kleinbuchstaben mit Unterstrich zwischen den Wörtern geschrieben (snake_case). Der Name einer Testfunktion soll klar zeigen, was getestet wird.

**Bei uns:** Testdateien und Testfunktionen folgen der pytest-Konvention. Alle Funktionen in `src/` und `tests/` sind inzwischen in snake_case benannt. Die Anleitung hält snake_case fest, damit es so bleibt.

**Quellen:**
- pytest-Doku, „Good Integration Practices“ (Test-Discovery): https://docs.pytest.org/goodpractices.html
- Real Python, „How Do You Choose Python Function Names?“ (zu PEP 8): https://realpython.com/python-function-names/
- University of Washington, CSE 163 Style Guide: https://courses.cs.washington.edu/courses/cse163/26su/style-guide

## 3. Fixtures

**Empfehlung:** Fixtures sind die Schritte und Daten, die einen Test vorbereiten. Fixtures, die mehrere Testdateien brauchen, gehören in eine `conftest.py`. pytest findet sie dort automatisch, ohne Import. Fixtures, die nur eine Datei braucht, bleiben in dieser Datei.

**Bei uns:** Fixtures werden noch selten genutzt (6 von 22 Dateien), eine `conftest.py` gibt es nicht. Die Anleitung empfiehlt Fixtures und eine `conftest.py` für geteilte Fixtures.

**Quellen:**
- pytest-Doku, „About fixtures“: https://docs.pytest.org/fixture.html
- pytest-Doku, „Fixtures reference“ (conftest.py): https://docs.pytest.org/en/9.0.x/reference/fixtures.html
- Brian Okken, „Python Testing with pytest“, Kapitel „Sharing Fixtures Through conftest.py“: https://www.oreilly.com/library/view/python-testing-with/9781680502848/f_0030.xhtml

## 4. Attrappen (Mocking)

**Empfehlung:** Code, der sich schwer testen lässt, etwa weil er auf das Netzwerk zugreift, wird im Test mit `monkeypatch` durch eine Attrappe ersetzt. Die Änderungen werden nach dem Test automatisch rückgängig gemacht. Die Attrappe lässt sich in eine Fixture packen, damit mehrere Tests sie nutzen können. Wichtig: Eine Funktion wird dort ersetzt, wo sie benutzt wird, nicht dort, wo sie definiert ist. Die Attrappen selbst kommen aus `unittest.mock` und merken sich, wie sie aufgerufen wurden.

**Bei uns:** Externe Dienste (LLM, Supabase, Document API) werden bereits ersetzt, aber auf unterschiedliche Weise. Die Anleitung legt fest: immer über eine Fixture und immer dort ersetzen, wo die Funktion benutzt wird.

**Quellen:**
- pytest-Doku, „How to monkeypatch/mock modules and environments“: https://docs.pytest.org/monkeypatch.html
- pytest-Quellcode, `monkeypatch.setattr` mit Verweis auf „Where to patch“: https://docs.pytest.org/en/8.0.x/_modules/_pytest/monkeypatch.html
- Python-Doku, `unittest.mock`: https://docs.python.org/3/library/unittest.mock.html
- DEV Community, „Python Mock Pitfall: Patch Where It Is Used, Not Where It Is Defined“: https://dev.to/recca0120/python-mock-pitfall-patch-where-it-is-used-not-where-it-is-defined-1j2m

## 5. Aufbau eines Tests (Arrange-Act-Assert)

**Empfehlung:** pytest teilt einen Test in vier Schritte: Vorbereiten (Arrange), Ausführen (Act), Prüfen (Assert) und Aufräumen (Cleanup). Das Ausführen ist genau eine Aktion, die das zu testende Verhalten auslöst. Tests, die viele Aktionen und Prüfungen abwechseln, sind schwer zu debuggen und zu pflegen.

**Bei uns:** Die meisten Tests folgen dem Muster bereits. Die Anleitung legt es fest, mit Leerzeilen zwischen den drei Teilen. Das Aufräumen übernehmen `tmp_path` und `monkeypatch` automatisch.

**Quellen:**
- pytest-Doku, „Anatomy of a test“: https://pytest.org/latest/explanation/anatomy.html
- Python Basics Tutorial, Kapitel „Test suite“: https://python-basics-tutorial.readthedocs.io/en/latest/_sources/test/pytest/testsuite.rst.txt

## Fazit

Die Regeln in [Einen Backend-Test schreiben](../how-to/write-backend-tests.md) entsprechen den Empfehlungen der pytest- und Python-Dokumentation. Wir erfinden keinen eigenen Standard, sondern halten den pytest-Standard für unser Projekt fest.
