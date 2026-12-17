# Write a backend test

How to write a test for the backend so that it matches our conventions.
The team agreed on these rules in the DEL-119 workshop on 2026-12-17.
Why we measure coverage and mark real LLM tests: see [decision records](../decisions/).

## What a ticket needs

A backend ticket is tested enough when all of this holds:

1. The tests are in the same ticket and pull request as the code. A pull request without a test
   says in its description why.
2. Each new or changed function with logic has a **unit test**: it calls the function alone
   and replaces everything it calls outside the function with a fake.
3. Each change that connects several of our modules has an **integration test**: it runs them
   together, for example `POST /ask` through `TestClient`, and fakes only the external services
   (LLM, embedding model, Supabase, Document API). See `tests/test_ask.py`.
4. The tests cover the normal case and at least one edge or error case.
5. The tests follow this guide, and every existing test still passes.
6. The code coverage of the backend stays at 85 % or higher. Measure it when you need it:
   see [Run the tests](#run-the-tests).

End-to-end tests (frontend, backend and database together) are not required.

## Copy this template

Start a new test file from this template. Replace the parts in `<…>` and delete what you do not need.

```python
"""Tests for <function>: <what the tests check, in one sentence>."""
from unittest.mock import MagicMock

import pytest

from compliance_search.<package> import <module>
from compliance_search.<package>.<module> import <function>


@pytest.fixture
def fake_<service>(monkeypatch):
    """Replace <called_function> so the test makes no real call."""
    fake = MagicMock()
    monkeypatch.setattr(<module>, "<called_function>", fake)
    return fake


def test_<function>_<does_what_in_the_normal_case>(fake_<service>):
    fake_<service>.return_value = <what the service returns>

    result = <function>(<input>)

    assert result == <expected result>


def test_<function>_<handles_which_error>(fake_<service>):
    fake_<service>.side_effect = <ErrorType>("<message>")

    with pytest.raises(<ErrorType>):
        <function>(<input>)


@pytest.mark.parametrize("value, expected", [
    (<input 1>, <expected 1>),
    (<input 2>, <expected 2>),
])
def test_<function>_<handles_several_inputs>(value, expected):
    assert <function>(value) == expected
```

## Where the test goes

1. Put the test in `backend/tests/`.
2. Name the file after the module it tests: `test_<module>.py`.
   Example: `query/retrieval/vector_search.py` → `tests/test_vector_search.py`.
3. Start the file with one sentence that says what it tests:

   ```python
   """Tests for search_similar_chunks: the order of the results and the request to Supabase."""
   ```

4. One test file per module. If a file grows past about 30 tests, split it by topic,
   for example `test_regulation_chunking.py` and `test_guideline_chunking.py`.

## How to name it

1. Name each test after the behaviour it checks, in snake_case, starting with `test_`:

   ```python
   def test_unchanged_pdfs_are_not_downloaded_again(): ...
   def test_send_api_request_translates_timeout(): ...
   ```

   Read the name as a sentence. If it fails, the name alone tells you what broke.

2. Avoid names that say nothing: `test_1`, `test_function`, `test_works`.
3. Name fixtures and helper functions in snake_case too: `fake_request`, `make_chunk`.
4. Name fakes after what they replace: `fake_request` replaces `send_api_request`.

## How to build it

1. Build every test in three parts, separated by a blank line: arrange, act, assert.

   ```python
   def test_returns_chunk_ids_in_order(fake_request):
       fake_request.return_value.json.return_value = [{"chunk_id": "doc1_3"}, {"chunk_id": "doc2_1"}]

       result = search_similar_chunks(MagicMock(), SUPABASE_URL, [0.1, 0.2])

       assert result == ["doc1_3", "doc2_1"]
   ```

2. Check one behaviour per test. Several `assert` lines are fine if they check the same behaviour.
3. Test the normal case and at least one edge or error case, for example empty input,
   a missing field or a timeout.
4. Check errors with `pytest.raises`:

   ```python
   with pytest.raises(OpenAITimeoutError):
       send_api_request(session, url)
   ```

5. Repeat the same check for several inputs with `@pytest.mark.parametrize` instead of copying the test.

## Replace external services with fakes

A normal test never calls the LLM, the embedding model, Supabase or the Document API.
Replace the function that makes the call with a fake. For the few tests that need the real LLM,
see [Tests with real LLM calls](#tests-with-real-llm-calls).

1. Write a fixture that creates the fake and swaps it in with `monkeypatch`:

   ```python
   import pytest
   from unittest.mock import MagicMock

   from compliance_search.query.retrieval import vector_search


   @pytest.fixture
   def fake_request(monkeypatch):
       fake = MagicMock()
       monkeypatch.setattr(vector_search, "send_api_request", fake)
       return fake
   ```

2. Patch the name in the module that uses it (`vector_search.send_api_request`),
   not in the module that defines it.
3. Use the fixture by naming it as an argument of the test: `def test_x(fake_request):`.
4. Set what the fake returns with `return_value`, and check how it was called with
   `fake.assert_called_once()` or `fake.call_args`.
5. Set environment variables with `monkeypatch.setenv("GATEWAY_KEY", "test-key")`, never with real keys.
6. Put a fixture that several test files need into `backend/tests/conftest.py`.

## Tests that need local files

1. Write files the test creates into `tmp_path`, never into `data/` or `out/`:

   ```python
   def test_read_chunks_reads_every_line(tmp_path):
       (tmp_path / "doc.jsonl").write_text('{"chunk_id": "a"}\n{"chunk_id": "b"}\n')
   ```

2. Keep small input files that the test needs in `backend/tests/fixtures/`.
3. If a test needs a PDF or Docling output that is not in Git, skip it with a reason.
   If the file is known before the test runs, use `skipif` above the test:

   ```python
   @pytest.mark.skipif(not INPUT.exists(), reason="Docling output of 32024R2956_EN not in out/")
   def test_german_sections(): ...
   ```

   If the file is only known inside the test, for example in a parametrized test, call `pytest.skip`:

   ```python
   path = real(doc_type, document_id)
   if not path.exists():
       pytest.skip(f"Docling output of {document_id} not in out/")
   ```

   Never just `return` when a file is missing. The test then passes without checking anything.
   See why tests were skipped with `uv run pytest -rs`.

## Tests with real LLM calls

Some things can only be checked against the real model, for example whether the LLM refuses
a question it cannot answer. Such a test calls the gateway and costs money, so it only runs
when you start it on purpose.

1. Mark the test with `@pytest.mark.llm`:

   ```python
   @pytest.mark.llm
   def test_llm_refuses_question_outside_the_corpus():
       """Calls gpt-6-luna once through the gateway."""
       ...
   ```

2. Say in its first sentence what it calls. Keep the number of calls small.
3. `uv run pytest` skips marked tests (see `addopts` in `backend/pyproject.toml`).
   Run them by hand from `backend/`:

   ```sh
   uv run --env-file ../setup/.env pytest -m llm
   ```

4. Never run them in a loop or in CI. Our budget is 10 USD per month.

## Run the tests

Run from `backend/`:

| Command | Runs |
|---|---|
| `uv run pytest` | all tests without real LLM calls |
| `uv run pytest tests/test_vector_search.py` | one file |
| `uv run pytest -k timeout` | every test with `timeout` in its name |
| `uv run pytest -v` | all tests, one line per test |
| `uv run pytest --cov=compliance_search --cov-report=term-missing --cov-fail-under=85` | all tests, plus the coverage per file; fails below 85 % |
| `uv run --env-file ../setup/.env pytest -m llm` | only the tests with real LLM calls (costs money) |

The summary at the end shows `passed`, `failed` and `skipped`. A skipped test prints its reason with `-rs`.
The coverage report lists the lines no test runs in the column `Missing`.

## Checklist before the pull request

- [ ] The tests are in the same pull request as the code, or the description says why not.
- [ ] The test file is `backend/tests/test_<module>.py` and starts with one sentence.
- [ ] Every test name says the behaviour it checks.
- [ ] New logic has unit tests, and changes across modules have an integration test.
- [ ] Each new function with logic has a test for the normal case and at least one edge or error case.
- [ ] Fakes are fixtures that use `monkeypatch`.
- [ ] Only tests marked `@pytest.mark.llm` call the real LLM; no test calls Supabase or the Document API.
- [ ] Tests that need local files use `tmp_path`, or skip with a reason (`skipif` or `pytest.skip`).
- [ ] `uv run pytest` passes on your machine, and the coverage is still at 85 % or higher.
