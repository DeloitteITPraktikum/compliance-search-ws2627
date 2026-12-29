# Evaluation scripts

The evaluation scripts grade a `POST /ask` endpoint against the 20 questions
in [`student_kit/sample.jsonl`](./student_kit/sample.jsonl). The shared metric
definitions are in [`student_kit/metrics.py`](./student_kit/metrics.py).

## Authenticated grader

Use [`grade_authenticated.py`](./grade_authenticated.py) when the app requires
a login before accepting `/ask` requests. The grader logs in once at
`{url}/auth/login`, then sends the returned bearer token with every `/ask`
request.

The metrics are the same as in `student_kit/grade.py`, which has no login and
therefore gets `401` from our `/ask`. The report also holds `backend_config` and
`grader`: `student_kit` or `gold` by the folder of the question file, `eigene Fragen`
for a file from anywhere else.

## Run it locally

Run all commands from the repository root. You need two terminals.

### 1. Set up `.env`

Copy [`setup/.env.example`](../setup/.env.example) to `setup/.env` if you have not
done so yet. The backend and the grader read these values:

| Variable | Used for |
|---|---|
| `GATEWAY_KEY`, `SUPABASE_API_KEY`, `JWT_SECRET` | The backend: models, database and login tokens |
| `GRADER_USERNAME`, `GRADER_PASSWORD` | The login of the grader. Use a regular account, not the admin |
| `KEY`, `DOCS_URL` | The document API, for the check that cited documents are current |
| `GATEWAY_URL` | The judge. Leave it unset to skip judge scoring |

No grader account yet? Start the backend (step 2) and open http://localhost:8000/docs.
Log in as an admin with `POST /auth/login`, paste the `access_token` under **Authorize**
and create a user with the role `user` with `POST /users`. Local backend and Render share
one database, so the account works for both.

Keep `.env` local. The grader does not write credentials or tokens to its report.

### 2. Start the backend

In the first terminal:

```sh
uv run --project backend --env-file setup/.env uvicorn compliance_search.api.app:app --port 8000
```

Wait for `Application startup complete` and leave the terminal open.

### 3. Run the grader

In the second terminal:

```sh
uv run --project backend --env-file setup/.env evals/grade_authenticated.py --url http://localhost:8000
```

The last lines name the JSON report and the PDF in `out/grader/`.

### Options

| Option | Effect |
|---|---|
| `--url` | The backend to grade. For Render: `https://compliance-search-ws2627.onrender.com`, without step 2 |
| `--judge-model` | The judge, by default `gpt-6-1-sol` as in the GitHub workflow. `gpt-6-luna` costs about a twelfth per call. Compare only runs with the same judge |
| `--gold` | Another JSONL file with questions, by default `evals/student_kit/sample.jsonl` |
| `--out` | Path and name of the report, for example `out/grader/my-run.json`. The name must end in `.json`; the PDF is stored next to it as `my-run.pdf`. An existing file is overwritten. Without this option, each run gets new files in `out/grader/`, named by time |
| `--save` | Also share the run with the team: it gets a `GraderReport#` number in the Supabase table `evaluation_runs`, and its PDF goes to the bucket `evaluation_reports` |

### If something fails

| Message | Cause |
|---|---|
| `Could not reach the login endpoint` | The backend is not running or has not finished starting |
| `Login failed with HTTP 401` | `GRADER_USERNAME` or `GRADER_PASSWORD` is wrong, or the account does not exist |
| `Login failed with HTTP 500` | Often a missing `JWT_SECRET`. The backend terminal shows the details |
| `HTTP Error 500` for a question in the report | The backend failed on this question, which then scores 0. Look for `Unhandled error on POST /ask` in the backend terminal |

## Where runs are stored

| Run | Stored in |
|---|---|
| Local | A new JSON file and a PDF with the same name in `out/grader/` at the repository root, for example `20261228-191500-lokal.json`. Git ignores the folder. With `--save` also in Supabase, like the workflow |
| GitHub workflow [`evaluate_compliance_search.yml`](../.github/workflows/evaluate_compliance_search.yml) | Always in the Supabase table `evaluation_runs` and the PDF in the bucket `evaluation_reports` (the workflow sets `--save`), plus both files as a workflow artifact |

The workflow runs as a check on pull requests to `main` that change `backend/src`. To grade a branch without one, start it by hand
in the Actions tab. It needs the repository secrets `GRADER_USERNAME` and `GRADER_PASSWORD`.
Before the first run with `--save`, apply the migrations for the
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
