# Evaluation scripts

The evaluation scripts grade a `POST /ask` endpoint against the 20 questions
in [`student_kit/sample.jsonl`](./student_kit/sample.jsonl). The shared metric
definitions are in [`student_kit/metrics.py`](./student_kit/metrics.py).

## Authenticated grader

Use [`grade_authenticated.py`](./grade_authenticated.py) when the app requires
a login before accepting `/ask` requests. The grader logs in once at
`{url}/auth/login`, then sends the returned bearer token with every `/ask`
request.

From `setup/`, add these values to the local `.env` file:

```dotenv
GRADER_USERNAME=your-grader-username
GRADER_PASSWORD=your-grader-password
KEY=your-document-api-and-judge-key
DOCS_URL=https://your-document-api
GATEWAY_URL=https://your-model-gateway/v1
```

Use a regular grader account, not the admin account. Keep `.env` local; the
grader does not print or store the login credentials or access token in its
report. `KEY`, `DOCS_URL`, and `GATEWAY_URL` remain separate from app login:
the key is used for the document API and optional judge. Leave `GATEWAY_URL`
unset to skip judge scoring.

Run from `setup/`:

```sh
uv run --project ../backend --env-file .env ../evals/grade_authenticated.py --url https://compliance-search-ws2627.onrender.com
```

The CLI also supports `--gold` to select another JSONL question catalog and
`--judge-model` to select the judge model. By default it reads
`evals/student_kit/sample.jsonl` and uses the same metrics as `student_kit/grade.py`.
The report also holds `backend_config`.

## Where runs are stored

| Run | Stored in |
|---|---|
| Local | A new file in `out/grader/` at the repository root, for example `20261228-191500-lokal.json`. Git ignores the folder. `--out` names another file |
| GitHub workflow [`evaluate_compliance_search.yml`](../.github/workflows/evaluate_compliance_search.yml) | Always in the Supabase table `evaluation_runs` (the workflow sets `--save`), plus the report as a workflow artifact |

The workflow needs the repository secrets `GRADER_USERNAME` and `GRADER_PASSWORD`.
Apply the [migration](../db/migrations/20261228120000_create_evaluation_runs.sql)
once before the first run. Each row holds:

| Column | Content |
|---|---|
| `id` | `GraderReport#0001`, `GraderReport#0002`, ... assigned by the database. A failed insert can leave a gap |
| `target` | `lokal` for a backend on localhost, which includes the workflow, else `web` |
| `backend_config` | All constants of [`backend_config.py`](../backend/src/compliance_search/backend_config.py) |
| `report` | The report without the backend URL |

The config comes from the checkout that runs the grader, not from the graded
backend. When you grade Render, check out the deployed commit first. For a local
backend, restart it after changing the config.

Compare runs in the Supabase SQL editor:

```sql
select id, created_at, target,
       backend_config->>'DEFAULT_LLM_MODEL' as llm,
       report->>'judge' as judge,
       report->'total'->>'citation_recall' as citation_recall
from evaluation_runs
order by run_number desc;
```
