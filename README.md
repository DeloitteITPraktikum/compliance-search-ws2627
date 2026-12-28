# compliance-search-ws2627

TU Darmstadt IT-Praktikum WS 2026/27: compliance search over EU financial regulation.

**New to the code?** [Follow a question or a PDF through the backend](docs/explanation/README.md) to see what runs today, where the demos fit, and which test to open first.

| Folder | Holds |
|---|---|
| [`setup/`](setup/README.md) | Start here: install uv, put your key in `.env`, run `uv run --env-file .env check.py` |
| [`backend/`](docs/reference/ask.md) | The app. Start `POST /ask` from `backend/` with `uv run --env-file ../setup/.env uvicorn compliance_search.api.app:app --port 8000` |
| [`frontend/`](frontend/README.md) | RegLens landing page and search. Start the backend, then run `npm ci` and `npm run dev` in `frontend/` |
| [`handbook/`](handbook/README.md) | The handbook. Start with [handbook/README.md](handbook/README.md) |
| [`docs/`](handbook/10-docs.md) | Your team's own docs and decision records |
| [`evals/`](evals/README.md) | Grade the app on the sample questions, [locally](evals/README.md#run-it-locally) or in the GitHub workflow. `student_kit/` holds the original kit |
| [`openapi/`](openapi/) | OpenAPI specs: [document API](openapi/document-api.json) (`https://tud-docs.pgoell.com`) and [model gateway](openapi/model-gateway.json) (`https://tud-llm.pgoell.com`, student routes only) |

Both services take your personal student key as a bearer token.
