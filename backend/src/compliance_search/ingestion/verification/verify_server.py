"""Interactive chunk viewer: pick any active document, parse, chunk and check it by eye.

Run it from the backend folder:

    .venv/bin/python -m compliance_search.ingestion.verification.verify_server [--host 127.0.0.1] [--port 8765] [--no-open]

and open http://127.0.0.1:8765. The page lists every active document whose doc type
has a parsing-chunking pipeline (delegated, implementing and regular regulations,
and consolidated texts).
Picking one downloads its PDF, parses and chunks it, renders its pages and shows the
same side-by-side view as the static compare.html of verify_viewer.py. The Pipeline
tab shows every Docling element with what each chunking step did to it
(chunker.trace_elements): its section, why it was dropped, its unit and chunks.

Where the documents come from (setup/.env is read automatically, set variables win):

- Supabase when SUPABASE_API_KEY is set (table documents, Storage bucket documents)
- otherwise the document API when GATEWAY_KEY (or KEY) is set

Each document gets a cache folder out/verify/<id>/:

    source.pdf            the downloaded PDF (downloaded again when its sha256 changes)
    chunks.jsonl          the chunks of the last run
    pages/page_01.png …   the rendered pages (see verify_viewer.page_filename)
    meta.json             sha256, page count and sizes, timing of the last run

The Docling parser (parsing/parser.py) is slow, so its elements are kept
in out/parsed/docling/<doc_type>/<id>/elements.jsonl. Chunking (chunking/chunker.py)
runs again on every load. Only elements with a matching source.sha256 are reused. Re-run
(force=true) also downloads, parses with Docling and renders again.
"""
from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import os
import re
import threading
import time
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import requests
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse

from compliance_search.backend_config import (
    ACTIVE_DOCUMENT_STATUS,
    VERIFY_DOCUMENT_LIST_TTL_SECONDS,
)
from compliance_search.ingestion.chunking.chunker import PipelineTrace, trace_elements
from compliance_search.ingestion.downloading.download import is_up_to_date, load_active_documents
from compliance_search.ingestion.local_output import LOCAL_OUTPUT, PARSED_FOLDER, REPOSITORY_ROOT, SOURCE_HASH_FILE
from compliance_search.ingestion.models.document_types import SUPPORTED_DOC_TYPES
from compliance_search.ingestion.verification.verify_viewer import (
    build_viewer_payload,
    page_filename,
    render_html,
    render_pages_info,
)

ENV_FILE = REPOSITORY_ROOT / "setup" / ".env"
VERIFY_ROOT = LOCAL_OUTPUT / "verify"
DOCLING_ROOT = PARSED_FOLDER / "docling"  # <doc_type>/<id>/elements.jsonl

DOCUMENT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$")
LIST_TTL_SECONDS = VERIFY_DOCUMENT_LIST_TTL_SECONDS
API_KEY_ENV_VARS = frozenset({"GATEWAY_KEY", "SUPABASE_API_KEY", "KEY"})


# --- environment ------------------------------------------------------------------

def load_env_file(path: Path = ENV_FILE) -> list[str]:
    """Load API keys from KEY=VALUE lines without overriding set variables.

    Done here and not with `uv run --env-file`, which breaks on the spaces in the
    repository path. Returns the names that were set.
    """
    if not path.is_file():
        return []
    loaded = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()
        if key in API_KEY_ENV_VARS and key not in os.environ:
            os.environ[key] = value
            loaded.append(key)
    return loaded


# --- where the documents come from ---------------------------------------------------

@dataclass
class DocumentSource:
    """The active documents and their PDFs, from Supabase or the document API."""

    kind: str  # "supabase" or "document_api"
    list_documents: Callable[[], list[dict[str, Any]]]  # active rows only
    download: Callable[[str], bytes]


def supabase_source(url: str, key: str) -> DocumentSource:
    from compliance_search.clients.rest.database_api import create_database_session, download_pdf

    session = create_database_session(key)
    return DocumentSource("supabase", lambda: load_active_documents(session, url),
                          lambda document_id: download_pdf(session, url, document_id))


def document_api_source(url: str, key: str) -> DocumentSource:
    from compliance_search.clients.rest.document_api import download_documents, list_documents
    from compliance_search.clients.rest.general_rest_api import start_session

    session = start_session(key)
    url = url.rstrip("/")

    def active() -> list[dict[str, Any]]:
        result = list_documents(session, url)
        rows = result.get("documents", []) if isinstance(result, dict) else result
        return [row for row in rows if row.get("status") == ACTIVE_DOCUMENT_STATUS]

    return DocumentSource("document_api", active, lambda document_id: download_documents(session, url, document_id))


def source_from_env() -> DocumentSource | None:
    """Supabase if SUPABASE_API_KEY is set, else the document API if GATEWAY_KEY or KEY is set."""
    from compliance_search.clients.clients_config import load_database_api_settings, load_document_api_settings

    database = load_database_api_settings()
    if database.supabaseApiKey:
        return supabase_source(database.supabaseUrl, database.supabaseApiKey)
    documents = load_document_api_settings()
    key = documents.gatewayKey or os.environ.get("KEY")
    if key:
        return document_api_source(documents.docsUrl, key)
    return None


# --- documents and pipelines -----------------------------------------------------

def supported_documents(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Active rows of a doc type with a pipeline, sorted by doc type, then id."""
    kept = [row for row in rows
            if row.get("status") == ACTIVE_DOCUMENT_STATUS
            and row.get("doc_type") in SUPPORTED_DOC_TYPES
            and row.get("id")]
    return sorted(kept, key=lambda row: (row["doc_type"], row["id"]))


def cache_dir(cache_root: Path, document_id: str) -> Path:
    return cache_root / document_id


def is_cached(cache_root: Path, document_id: str, expected_hash: str | None) -> bool:
    folder = cache_dir(cache_root, document_id)
    meta = read_json(folder / "meta.json")
    if not meta or (expected_hash and meta.get("sha256") != expected_hash):
        return False
    return (folder / "chunks.jsonl").is_file()


def read_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def docling_elements_path(document: dict[str, Any], docling_root: Path | None = None) -> Path:
    """Where the Docling elements of this document are kept: out/parsed/docling/<doc_type>/<id>/elements.jsonl."""
    return (docling_root or DOCLING_ROOT) / document["doc_type"] / document["id"] / "elements.jsonl"


def run_docling(document: dict[str, Any], pdf_path: Path, pdf_hash: str, force: bool) -> PipelineTrace:
    """Docling elements (parsed once, then kept) + the chunker, traced: the chunks and what each step did."""
    from compliance_search.ingestion.chunking.chunk_documents import document_metadata, read_elements

    elements_path = docling_elements_path(document)
    source_hash = elements_path.with_name(SOURCE_HASH_FILE)
    if (not force and elements_path.is_file() and source_hash.is_file()
            and source_hash.read_text(encoding="ascii") == pdf_hash):
        elements = read_elements(elements_path)
    else:
        from compliance_search.ingestion.parsing.parse_documents import write_elements
        from compliance_search.ingestion.parsing.parser import parse_pdf

        elements = parse_pdf(pdf_path)
        write_elements(elements, elements_path, pdf_hash)
    return trace_elements(elements, document_metadata(document["id"], elements, document))


def page_url(document_id: str, number: int) -> str:
    return f"/api/documents/{document_id}/pages/{number}.png"


def process_document(source: DocumentSource, document: dict[str, Any], cache_root: Path,
                     force: bool = False) -> dict[str, Any]:
    """Download, parse, chunk and render one document and return the viewer data."""
    started = time.perf_counter()
    document_id = document["id"]
    folder = cache_dir(cache_root, document_id)
    folder.mkdir(parents=True, exist_ok=True)
    pdf_path, meta_path = folder / "source.pdf", folder / "meta.json"
    meta = read_json(meta_path)

    # 1. download, unless the cached PDF still has the expected hash
    step = time.perf_counter()
    pdf_hash = document.get("sha256")
    fresh_pdf = force or not is_up_to_date(pdf_path, pdf_hash)
    if fresh_pdf:
        pdf_bytes = source.download(document_id)
        if not pdf_bytes.startswith(b"%PDF"):
            raise DownloadError(f"{document_id}: the download is not a PDF")
        pdf_hash = hashlib.sha256(pdf_bytes).hexdigest()
        pdf_path.write_bytes(pdf_bytes)
    download_s = time.perf_counter() - step

    # 2. parse (once, kept) and chunk (always: fast, and code changes show up at once)
    step = time.perf_counter()
    trace = run_docling(document, pdf_path, pdf_hash, force)
    chunks = trace.chunks
    if not chunks:
        raise ValueError("no chunks")
    with (folder / "chunks.jsonl").open("w", encoding="utf-8") as file:
        for chunk in chunks:
            file.write(chunk.model_dump_json() + "\n")
    parse_chunk_s = time.perf_counter() - step

    # 3. render the pages (kept unless the PDF is new or force)
    step = time.perf_counter()
    pages = render_pages_info(pdf_path, folder / "pages", force or meta.get("sha256") != pdf_hash)
    render_s = time.perf_counter() - step

    page_count = pages["page_count"]
    data = build_viewer_payload(chunks, page_count, f"{document_id}.pdf",
                                page_urls=[page_url(document_id, number) for number in range(1, page_count + 1)],
                                page_sizes=pages["sizes"],
                                elements=[dataclasses.asdict(row) for row in trace.elements])
    timing = {key: round(value, 2) for key, value in
              {"download_s": download_s, "parse_chunk_s": parse_chunk_s, "render_s": render_s,
               "total_s": time.perf_counter() - started}.items()}
    meta.update({"document_id": document_id, "sha256": pdf_hash,
                 "page_count": page_count, "page_sizes": pages["sizes"], "chunk_count": len(chunks),
                 "problem_count": len(data["problems"]), "timing": timing, "source": source.kind,
                 "processed_at": time.strftime("%Y-%m-%dT%H:%M:%S")})
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return {**data, "timing": timing, "source": source.kind,
            "title": document.get("title") or data["context"], "downloaded": fresh_pdf}


class DownloadError(RuntimeError):
    """The PDF could not be downloaded."""


# --- the app -----------------------------------------------------------------------

@dataclass
class ServerState:
    source_factory: Callable[[], DocumentSource | None]
    cache_root: Path
    source: DocumentSource | None = None
    rows: list[dict[str, Any]] = field(default_factory=list)
    loaded_at: float = 0.0
    lock: threading.Lock = field(default_factory=threading.Lock)
    document_locks: dict[str, threading.Lock] = field(default_factory=dict)

    def get_source(self) -> DocumentSource:
        if self.source is None:
            self.source = self.source_factory()
        if self.source is None:
            raise HTTPException(503, "No document source: set SUPABASE_API_KEY (or GATEWAY_KEY) in setup/.env.")
        return self.source

    def documents(self, refresh: bool = False) -> list[dict[str, Any]]:
        source = self.get_source()
        with self.lock:
            if refresh or not self.loaded_at or time.monotonic() - self.loaded_at > LIST_TTL_SECONDS:
                try:
                    self.rows = supported_documents(source.list_documents())
                except Exception as error:
                    raise HTTPException(502, f"Could not list the documents ({source.kind}): {error}") from error
                self.loaded_at = time.monotonic()
            return self.rows

    def document_lock(self, document_id: str) -> threading.Lock:
        with self.lock:
            return self.document_locks.setdefault(document_id, threading.Lock())


def check_document_id(document_id: str) -> None:
    if not DOCUMENT_ID.match(document_id) or ".." in document_id:
        raise HTTPException(400, f"Invalid document id: {document_id!r}")


def create_app(source_factory: Callable[[], DocumentSource | None] = source_from_env,
               cache_root: Path = VERIFY_ROOT) -> FastAPI:
    app = FastAPI(title="PDF & Chunk Viewer")
    server = ServerState(source_factory, cache_root)

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        return HTMLResponse(render_html(None, interactive=True), headers={"Cache-Control": "no-store"})

    @app.get("/api/documents")
    def list_documents(refresh: bool = False) -> dict[str, Any]:
        documents = []
        for row in server.documents(refresh):
            documents.append({
                "id": row["id"], "title": row.get("title"), "doc_type": row["doc_type"],
                "language": row.get("language"), "pages": row.get("pages"), "version_date": row.get("version_date"),
                "sha256": row.get("sha256"), "cached": is_cached(server.cache_root, row["id"], row.get("sha256")),
            })
        return {"source": server.get_source().kind, "count": len(documents), "documents": documents}

    @app.post("/api/documents/{document_id}/process")
    def process(document_id: str, force: bool = False) -> dict[str, Any]:
        check_document_id(document_id)
        rows = server.documents()
        document = next((row for row in rows if row["id"] == document_id), None)
        if document is None:  # maybe new since the list was loaded
            document = next((row for row in server.documents(refresh=True) if row["id"] == document_id), None)
        if document is None:
            raise HTTPException(404, f"{document_id} is not an active document with a parsing-chunking pipeline.")
        with server.document_lock(document_id):
            try:
                return process_document(server.get_source(), document, server.cache_root, force)
            except HTTPException:
                raise
            except DownloadError as error:
                raise HTTPException(502, str(error)) from error
            except requests.RequestException as error:
                raise HTTPException(502, f"{document_id}: download failed: {error}") from error
            except ValueError as error:  # parser or chunker rejected the document
                raise HTTPException(422, f"{document_id}: parsing or chunking failed: {error}") from error
            except Exception as error:  # noqa: BLE001 - report every failure, never crash the server
                raise HTTPException(500, f"{document_id}: {type(error).__name__}: {error}") from error

    @app.get("/api/documents/{document_id}/pages/{page_number}.png")
    def page(document_id: str, page_number: int) -> FileResponse:
        check_document_id(document_id)
        if page_number < 1:
            raise HTTPException(404, "Pages start at 1.")
        path = cache_dir(server.cache_root, document_id) / "pages" / page_filename(page_number)
        if not path.is_file():
            raise HTTPException(404, f"Page {page_number} of {document_id} is not rendered yet.")
        return FileResponse(path, media_type="image/png", headers={"Cache-Control": "no-cache"})

    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="Interactive PDF-vs-chunks viewer for every active document.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-open", action="store_true", help="do not open the browser")
    arguments = parser.parse_args()

    loaded = load_env_file()
    print(f"Environment: {len(loaded)} variables from {ENV_FILE}" if loaded else f"Environment: no new variables from {ENV_FILE}")
    source = source_from_env()
    if source is None:
        print("WARNING: neither SUPABASE_API_KEY nor GATEWAY_KEY is set; the document list will be empty.")
    else:
        print(f"Documents from: {source.kind}")

    import uvicorn

    url = f"http://{arguments.host}:{arguments.port}"
    print(f"\n  PDF & Chunk Viewer: {url}\n")
    if not arguments.no_open:
        threading.Timer(1.0, webbrowser.open, args=(url,)).start()
    uvicorn.run(create_app(lambda: source), host=arguments.host, port=arguments.port, log_level="warning")


if __name__ == "__main__":
    main()
