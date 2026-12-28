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
The report also holds `backend_config` and `grader`: `student_kit` or `gold` by the folder
of the question file, `eigene Fragen` for a file from anywhere else.

## Where runs are stored

| Run | Stored in |
|---|---|
| Local | A new JSON file and a PDF with the same name in `out/grader/` at the repository root, for example `20261228-191500-lokal.json`. Git ignores the folder. `--out` names another JSON file |
| GitHub workflow [`evaluate_compliance_search.yml`](../.github/workflows/evaluate_compliance_search.yml) | Always in the Supabase table `evaluation_runs` and the PDF in the bucket `evaluation_reports` (the workflow sets `--save`), plus both files as a workflow artifact |

The workflow needs the repository secrets `GRADER_USERNAME` and `GRADER_PASSWORD`.
Before the first run, apply the migrations for the
[table](../db/migrations/20261228120000_create_evaluation_runs.sql) and the
[bucket](../db/migrations/20261228130000_create_evaluation_reports_bucket.sql) once.
Each row holds:

| Column | Content |
|---|---|
| `id` | `GraderReport#0001`, `GraderReport#0002`, ... assigned by the database. A failed insert can leave a gap |
| `target` | `lokal` for a backend on localhost, which includes the workflow, else `web` |
| `backend_config` | All constants of [`backend_config.py`](../backend/src/compliance_search/backend_config.py) |
| `report` | The report without the backend URL |

The config comes from the checkout that runs the grader, not from the graded
backend. When you grade Render, check out the deployed commit first. For a local
backend, restart it after changing the config.

### The PDF

[`report_pdf.py`](./report_pdf.py) lays out the PDF: total scores, the main config
values, scores per level and per question, then the details of every question that
needs a look. `PROBLEM_RULES` in that file decides which questions these are.

`GraderReport#0001` is stored as `GraderReport-0001.pdf`, because a `#` cuts off
the rest of a URL. The bucket is private: open the files in the Supabase dashboard
under Storage.

### Compare runs

Run this in the Supabase SQL editor:

```sql
select id, created_at, target,
       backend_config->>'DEFAULT_LLM_MODEL' as llm,
       report->>'judge' as judge,
       report->'total'->>'citation_recall' as citation_recall
from evaluation_runs
order by run_number desc;
```
