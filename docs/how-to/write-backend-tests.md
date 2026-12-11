# Write a backend test

How to write a test for the backend so that it matches our conventions.
Why we test this way: see [decision record](../decisions/).

## Where the test goes

1. Put the test in `backend/tests/`.
2. Name the file after the module it tests: `test_<module>.py`.
   Example: `query/retrieval/vector_search.py` → `tests/test_vector_search.py`.
3. Start the file with one sentence that says what it tests:

   ```python
   """Tests for searchSimilarChunks: the order of the results and the request to Supabase."""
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
4. Name fakes after what they replace: `fake_request` replaces `sendApiRequest`.

## How to build it

1. Build every test in three parts, separated by a blank line: arrange, act, assert.

   ```python
   def test_returns_chunk_ids_in_order(fake_request):
       fake_request.return_value.json.return_value = [{"chunk_id": "doc1_3"}, {"chunk_id": "doc2_1"}]

       result = searchSimilarChunks(MagicMock(), SUPABASE_URL, [0.1, 0.2])

       assert result == ["doc1_3", "doc2_1"]
   ```

2. Check one behaviour per test. Several `assert` lines are fine if they check the same behaviour.
3. Test the normal case and at least one edge or error case, for example empty input,
   a missing field or a timeout. How many tests a change needs: see [decision record](../decisions/).
4. Check errors with `pytest.raises`:

   ```python
   with pytest.raises(OpenAITimeoutError):
       sendApiRequest(session, url)
   ```

5. Repeat the same check for several inputs with `@pytest.mark.parametrize` instead of copying the test.

## Replace external services with fakes

A test never calls the LLM, the embedding model, Supabase or the Document API.
Replace the function that makes the call with a fake.

1. Write a fixture that creates the fake and swaps it in with `monkeypatch`:

   ```python
   import pytest
   from unittest.mock import MagicMock

   from compliance_search.query.retrieval import vector_search


   @pytest.fixture
   def fake_request(monkeypatch):
       fake = MagicMock()
       monkeypatch.setattr(vector_search, "sendApiRequest", fake)
       return fake
   ```

2. Patch the name in the module that uses it (`vector_search.sendApiRequest`),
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

## Manual checks with real calls

Some things can only be checked against the real service, for example whether the LLM refuses
a question it cannot answer. Write a manual check for those.

1. Name the file `<topic>_check.py`, for example `prompt_check.py`. Do not start it with `test_`,
   so pytest does not run it.
2. Keep it out of `backend/tests/`.
3. Say at the top what it calls and roughly what one run costs.
4. Run it by hand from `backend/`:

   ```sh
   uv run --env-file ../setup/.env python -m compliance_search.query.answer.prompt_check
   ```

## Run the tests

Run from `backend/`:

| Command | Runs |
|---|---|
| `uv run pytest` | all tests |
| `uv run pytest tests/test_vector_search.py` | one file |
| `uv run pytest -k timeout` | every test with `timeout` in its name |
| `uv run pytest -v` | all tests, one line per test |

The summary at the end shows `passed`, `failed` and `skipped`. A skipped test prints its reason with `-rs`.

## Checklist before the pull request

- [ ] The test file is `backend/tests/test_<module>.py` and starts with one sentence.
- [ ] Every test name says the behaviour it checks.
- [ ] Each new function with logic has a test for the normal case and at least one edge or error case.
- [ ] No test calls the LLM, the embedding model, Supabase or the Document API.
- [ ] Tests that need local files use `tmp_path`, or skip with a reason (`skipif` or `pytest.skip`).
- [ ] `uv run pytest` passes on your machine.