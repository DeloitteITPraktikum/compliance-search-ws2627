"""Grade an authenticated ``POST /ask`` endpoint against the sample questions.

Set GRADER_USERNAME and GRADER_PASSWORD for the app login. KEY, DOCS_URL and
GATEWAY_URL continue to configure the document API and optional judge.

Every report includes the local backend_config.py and goes to out/grader/ unless
--out names another file. A PDF version is written next to it. With --save, which
the GitHub workflow sets, the run is also stored in the Supabase table
evaluation_runs and its PDF in the bucket evaluation_reports. This needs SUPABASE_API_KEY.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
from datetime import datetime
from functools import partial
from pathlib import Path

EVALS_DIR = Path(__file__).resolve().parent
if str(EVALS_DIR) not in sys.path:
    sys.path.insert(0, str(EVALS_DIR))

from report_pdf import build_report_pdf
from student_kit.keys import fetch_documents, key_of
from student_kit.metrics import STRETCH, grade_item, judge, mean_scores, post_json, table

from compliance_search import backend_config
from compliance_search.backend_config import EVALUATION_REPORTS_BUCKET, EVALUATION_RUNS_TABLE
from compliance_search.clients.clients_config import load_database_api_settings
from compliance_search.clients.rest.database_api import create_database_session, insert_table_row, upload_pdf
from compliance_search.local_output_config import GRADER_REPORTS_FOLDER


def authenticate(url, username=None, password=None):
    username = os.environ.get("GRADER_USERNAME") if username is None else username
    password = os.environ.get("GRADER_PASSWORD") if password is None else password
    if not username or not password:
        raise RuntimeError(
            "Set both GRADER_USERNAME and GRADER_PASSWORD before running the grader."
        )

    try:
        response = post_json(
            url.rstrip("/") + "/auth/login",
            {"username": username, "password": password},
        )
    except urllib.error.HTTPError as error:
        raise RuntimeError(
            f"Login failed with HTTP {error.code}; check the grader account credentials."
        ) from None
    except urllib.error.URLError as error:
        raise RuntimeError(f"Could not reach the login endpoint: {error.reason}") from None

    token = response.get("access_token") if isinstance(response, dict) else None
    if not isinstance(token, str) or not token:
        raise RuntimeError("Login failed: response did not contain an access_token.")
    return token


def _safe_error(error, secrets):
    message = str(error)
    for secret in secrets:
        if secret:
            message = message.replace(secret, "[redacted]")
    return message


def grade_all_authenticated(items, url, key_func, token, documents=None, judge_fn=None,
                            secrets=()):
    rows = []
    headers = {"Authorization": f"Bearer {token}"}
    for item in items:
        try:
            response = post_json(
                url.rstrip("/") + "/ask",
                {"question": item["question"]},
                headers=headers,
            )
            error = None
        except Exception as exc:
            response = {}
            error = _safe_error(exc, secrets)
        rows.append({
            "id": item["id"],
            "level": item["level"],
            "difficulty": item.get("difficulty", "standard"),
            "question": item["question"],
            "expected_answer": item["expected_answer"],
            "error": error,
            "answer": response.get("answer"),
            "citations": response.get("citations"),
            "retrieved": response.get("retrieved"),
            **grade_item(item, response, key_func, documents, judge_fn),
        })

    levels = sorted({row["level"] for row in rows},
                    key=lambda level: (isinstance(level, str), level))
    stretch = [row for row in rows if row["level"] in STRETCH]
    headline = [row for row in rows if row["level"] not in STRETCH]
    return {
        "total": mean_scores(headline),
        "by_level": {
            str(level): mean_scores([row for row in rows if row["level"] == level])
            for level in levels
        },
        "by_difficulty": {
            difficulty: mean_scores([row for row in headline if row["difficulty"] == difficulty])
            for difficulty in sorted({row["difficulty"] for row in headline})
        },
        "stretch": mean_scores(stretch) if stretch else None,
        "stretch_in_total": False,
        "items": rows,
    }


def run(url, gold_path, judge_model=None):
    username = os.environ.get("GRADER_USERNAME")
    password = os.environ.get("GRADER_PASSWORD")
    token = authenticate(url, username, password)

    items = [
        json.loads(line)
        for line in Path(gold_path).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    documents = fetch_documents()
    families = {doc["id"]: doc["family_id"] for doc in documents}
    corrigenda = {doc["id"] for doc in documents if doc.get("doc_type") == "corrigendum"}
    gateway = os.environ.get("GATEWAY_URL")
    judge_fn = (
        partial(judge, model=judge_model, gateway_url=gateway, key=os.environ["KEY"])
        if judge_model and gateway
        else None
    )
    report = {
        "url": url,
        "grader": grader_kind_of(gold_path),
        "gold": Path(gold_path).name,
        "judge": judge_model if judge_fn else "skipped: GATEWAY_URL is not set",
        "backend_config": backend_config_snapshot(),
        **grade_all_authenticated(
            items,
            url,
            partial(key_of, families=families, corrigenda=corrigenda),
            token,
            {doc["id"]: doc for doc in documents},
            judge_fn,
            secrets=(username, password, token),
        ),
    }
    return report


def backend_config_snapshot():
    """All constants of the local backend_config.py. The file holds no credentials."""
    return {name: value for name, value in vars(backend_config).items() if name.isupper()}


def grader_kind_of(gold_path):
    """'student_kit' or 'gold' by the folder of the question file, 'eigene Fragen' for any other file."""
    folder = Path(gold_path).resolve().parent
    return folder.name if folder in (EVALS_DIR / "student_kit", EVALS_DIR / "gold") else "eigene Fragen"


def target_of(url):
    """'lokal' for a backend on this machine, else 'web'."""
    host = urllib.parse.urlsplit(url).hostname
    return "lokal" if host in ("localhost", "127.0.0.1", "::1") else "web"


def save_run(report, settings):
    """Store the run without its URL and return the ID the database assigned."""
    row = {
        "target": target_of(report["url"]),
        "backend_config": report["backend_config"],
        "report": {
            name: value for name, value in report.items() if name not in ("url", "backend_config")
        },
    }
    with create_database_session(settings.supabaseApiKey) as session:
        rows = insert_table_row(session, settings.supabaseUrl, EVALUATION_RUNS_TABLE, row)
    return rows[0]["id"]


def save_pdf(pdf, run_id, settings):
    """Upload the PDF of a saved run and return its path in Supabase Storage."""
    name = run_id.replace("#", "-")  # a # would cut off the rest of the upload URL
    with create_database_session(settings.supabaseApiKey) as session:
        upload_pdf(session, settings.supabaseUrl, pdf, name, bucket=EVALUATION_REPORTS_BUCKET)
    return f"{EVALUATION_REPORTS_BUCKET}/{name}.pdf"


def main():
    parser = argparse.ArgumentParser(
        description="Grade an authenticated POST /ask endpoint against the sample questions."
    )
    parser.add_argument("--url", required=True)
    parser.add_argument(
        "--gold",
        default=str(Path(__file__).resolve().parent / "student_kit" / "sample.jsonl"),
    )
    parser.add_argument("--judge-model", default="gpt-6-1-sol")
    parser.add_argument("--out", type=Path, help="report file (default: a new file in out/grader/)")
    parser.add_argument(
        "--save", action="store_true", help="also store the run in Supabase (set by the GitHub workflow)",
    )
    args = parser.parse_args()
    database = load_database_api_settings()
    # Check first: a missing key must not surface after a paid run.
    if args.save and not database.supabaseApiKey:
        raise RuntimeError("--save needs SUPABASE_API_KEY.")
    started_at = datetime.now().astimezone()
    target = target_of(args.url)
    out = args.out or GRADER_REPORTS_FOLDER / f"{started_at:%Y%m%d-%H%M%S}-{target}.json"
    report = run(args.url, args.gold, args.judge_model)
    print(table(report))
    print(f"judge: {report['judge']} (scale 0 to 2)")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"report: {out}")
    # The JSON file and the database row come first, so a PDF problem never loses a run.
    run_id = save_run(report, database) if args.save else None
    if run_id:
        print(f"saved: {run_id}")
    pdf = build_report_pdf(report, run_id or "Lokaler Grader-Lauf", started_at, target)
    out.with_suffix(".pdf").write_bytes(pdf)
    print(f"pdf: {out.with_suffix('.pdf')}")
    if run_id:
        print(f"uploaded: {save_pdf(pdf, run_id, database)}")


if __name__ == "__main__":
    main()
