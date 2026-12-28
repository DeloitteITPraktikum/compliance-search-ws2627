# POST /ask

The grader and the [RegLens frontend](../../frontend/README.md) both call [the handbook interface](../../handbook/01-task.md#the-interface-we-test). The response includes the full PDF page range alongside `page`.

The API and [terminal](../../backend/src/compliance_search/query/answer/README.md) use the same [answer pipeline](../../backend/src/compliance_search/query/answer/answer_pipeline.py). Each valid question uses the gateway and reads Supabase. Set `GATEWAY_KEY` and `SUPABASE_API_KEY` using [the environment template](../../setup/.env.example). Backend service URLs and other defaults are configured in [backend_config.py](../../backend/src/compliance_search/backend_config.py); only API credentials are read from the environment. The database needs the [current migrations](document-synchronization.md#deployment) and indexed passages.

## Start the app

From `backend/`:

```sh
uv sync
uv run --env-file ../setup/.env uvicorn compliance_search.api.app:app --port 8000
```

The app listens on `http://localhost:8000`. Use `--env-file .env` instead if the credentials are in `backend/.env`. Omit the flag if they are already exported.
FastAPI serves interactive docs at `http://localhost:8000/docs`.

## Login

`POST /ask` needs a logged-in user of any role. Get a token from `POST /auth/login` with a username and password, then send it as a Bearer token:

```sh
TOKEN=$(curl -s -X POST http://localhost:8000/auth/login -H 'content-type: application/json' \
  -d '{"username": "anna", "password": "..."}' | python -c 'import sys, json; print(json.load(sys.stdin)["access_token"])')
```

The token is valid for `JWT_EXPIRE_MINUTES` (default 480). Missing, invalid or expired tokens get `401`. Set `JWT_SECRET` in [the environment template](../../setup/.env.example); without it the app refuses to issue tokens.

The first admin comes from `ADMIN_USERNAME` and `ADMIN_PASSWORD` at startup, only while no admin exists. Admins create and manage other users with `POST /users`, `GET /users`, `PATCH /users/{username}` and `DELETE /users/{username}`. Each user changes their own password with `POST /auth/change-password`. Passwords are stored only as Argon2 hashes in the `users` table ([migration](../../db/migrations/20261214120000_create_users.sql)).

## Request

```sh
curl -X POST http://localhost:8000/ask -H 'content-type: application/json' \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"question": "How often must a financial entity run threat-led penetration tests?"}'
```

| Field | Type | Meaning |
|---|---|---|
| `question` | string, required | The question. Leading and trailing whitespace is removed. Must not be empty |
| `chat_id` | UUID, optional | The chat to [save](#saved-chats) the question and answer to. Without it nothing is saved |

## Response

Status `200`:

```json
{
  "answer": "At least every 3 years [1].",
  "citations": [
    {"document_id": "32022R2554_EN", "version": "2022-12-14", "article": "Article 26",
     "page": 46, "page_start": 46, "page_end": 46,
     "quote": "shall carry out at least every 3 years advanced testing by means of TLPT"}
  ],
  "retrieved": [{"document_id": "32022R2554_EN", "article": "Article 26"}]
}
```

| Field | Type | Meaning |
|---|---|---|
| `answer` | string | The answer text |
| `citations` | list | The sources the answer rests on |
| `citations[].document_id` | string | `id` from the document API |
| `citations[].version` | string | `version_date` from the document API |
| `citations[].article` | string | The article label, for example `Article 26` |
| `citations[].page` | integer | PDF jump target, equal to `page_start` |
| `citations[].page_start` | integer | First PDF page of the cited passage |
| `citations[].page_end` | integer | Last PDF page of the cited passage, inclusive |
| `citations[].quote` | string | The quoted passage |
| `retrieved` | list | Up to 10 passages from vector search, best first |
| `retrieved[].document_id` | string | `id` from the document API |
| `retrieved[].article` | string | The article label |

For a single page, both values are equal. For pages 45–46, the API returns `"page_start": 45, "page_end": 46`. The index records the passage boundaries, so the exact page of a quote within that range is unknown.

Square brackets in `answer` are reserved for citation markers. Each marker refers to a one-based position in `citations`. Multiple references appear as separate markers such as `[1] [2]`. A malformed marker invalidates the answer even if other markers are valid.

A passage can contribute multiple distinct quotes. The backend matches each quote against the passage text, allowing differences in whitespace and XML escaping. A quote must preserve whole words and numbers. For example, `5 days` cannot be quoted from `15 days`. This check cannot prove the model interpreted the passage correctly.

An unanswerable question returns the fixed refusal in the question language with empty citations and the available search hits. If the model returns invalid JSON, citations or quotes, the API returns HTTP 500 without asking the model for another answer.

The [models](../../backend/src/compliance_search/models.py) define the response fields.

## Errors

Errors use FastAPI's default format: a JSON object with a `detail` field.

| Status | When | Body |
|---|---|---|
| `401` | No Bearer token, or the token is invalid, expired, or belongs to a deleted user | `{"detail": "Not authenticated."}` |
| `422` | `question` is missing, empty, only whitespace or not a string, `chat_id` is not a UUID, or the body is not valid JSON | `{"detail": [{"type": "missing", "loc": ["body", "question"], "msg": "Field required", ...}]}` |
| `500` | An unexpected error inside the app. The details go to the server log | `{"detail": "Internal server error"}` |

## Saved chats

The frontend picks a new UUID for each chat and sends it as `chat_id` with every question.
The first question creates the chat and becomes its title. Saving does not change the answer:
each question is still answered independently. The grader sends no `chat_id`, so its runs leave no chats behind.

The response header `X-Chat-Saved` is `true` or `false` when a `chat_id` was sent. If saving fails,
the answer is still returned and the error goes to the server log. This also happens if the chat
belongs to another user.

These routes need the same Bearer token as `POST /ask` and only reach the caller's own chats:

| Route | Result |
|---|---|
| `GET /chats` | `id`, `title` and `updated_at` of each chat, the most recently used first |
| `GET /chats/{chat_id}` | `id`, `title` and `turns`, oldest first. Each turn has the `question` and the full `response` of `POST /ask` |
| `DELETE /chats/{chat_id}` | Deletes the chat permanently and returns `204` |

An unknown chat and a chat of another user both return `404`, also for admins. Deleting a user deletes
their chats. The [chat store](../../backend/src/compliance_search/chats/chat_store.py) reads and writes the
tables from the [chats migration](../../db/migrations/20261228140000_create_chats.sql). Each row in `chat_turns` has
the ID `<chat_id>#<number>`, counted from 1 in each chat. Anyone with direct access
to the Supabase project can read the stored questions.

## Source links

When a reader opens a citation, the UI calls two read-only FastAPI routes. Both need the same
Bearer token as `POST /ask` and return `401` without it.
Both read the copy that the [document sync](document-synchronization.md) keeps in Supabase:
metadata from the `documents` table and PDFs from the `documents` storage bucket. They need
`SUPABASE_API_KEY` and never call the external document service. A change by the publisher
therefore appears after the next sync.

| Route | Result |
|---|---|
| `GET /documents/{document_id}` | `id`, `title`, `version_date`, `attribution` and `binding_note` from the cited edition |
| `GET /documents/{document_id}/file` | Original PDF bytes as `application/pdf`. The UI loads it with the token and opens it as a local blob URL, with `#page=46` to jump to a page. |

The UI compares the ID and version date with the citation before displaying the
[original legal notice](../../handbook/05-corpus.md#the-legal-notice) and the PDF.
If Supabase cannot supply that edition, the cited quote remains readable.
Missing and deleted documents return 404 and 410 respectively. If Supabase fails or a PDF is missing
from storage, the routes return 502.

## Tests

From `backend/`:

```sh
uv run pytest
```
