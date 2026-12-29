# Setup

Scripts that check your access to the model gateway and the document API before you write any code.

```sh
cp .env.example .env                 # then paste your key into .env
uv run --env-file .env check.py      # five lines that start with ok
```

| Script | What it does |
|---|---|
| `check.py` | All checks in one run. Costs a fraction of a cent |
| `chat.py` | Streams one answer. `--model mock` costs nothing |
| `embed.py` | Embeds two texts, German and English |
| `list_documents.py` | Lists the documents with status, language and pages |
| `download_pdf.py` | Saves one PDF to `downloads/`, default `32025R0301_EN` |
| `download_all_pdfs.py` | Saves every available PDF to `downloads/` without replacing existing files |

`.env` also sets `KEY`, `DOCS_URL` and `GATEWAY_URL` for the [grader](../evals/README.md#run-it-locally).
In CI, [`evaluate_compliance_search.yml`](../.github/workflows/evaluate_compliance_search.yml) grades your app with the team key `CI_GATEWAY_KEY`. It runs as a check on pull requests to `main` that change `backend/src`; start it by hand for a branch without one.

Install steps and fixes for common errors: [Quickstart](../handbook/02-quickstart.md).
