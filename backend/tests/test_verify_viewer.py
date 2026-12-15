import json

from fastapi.testclient import TestClient

from compliance_search.ingestion.chunking.chunker import ElementTrace, PipelineTrace
from compliance_search.ingestion.verification import verify_server
from compliance_search.ingestion.verification.verify_viewer import (
    PAGE_PATTERN, RENDER_SCRIPT, build_viewer_data, page_filename, render_html,
)
from compliance_search.models import Chunk


def chunk(label, unit_type="annex", text="Some text.", part=1):
    return Chunk(chunk_id=f"32024R2956_EN#{unit_type}#{label}#part-{part:03d}", document_id="32024R2956_EN",
                 family_id="32024R2956", version="2024-11-29", language="EN", doc_type="implementing_regulation",
                 unit_type=unit_type, label=label, chunk_part=part, title=None, headings=[], page_start=3, page_end=4,
                 text=text, embedding_text=f"Context | {label}\n{text}", chunker_version="3", text_hash="x")


# Does each chunk get its grader key, filter group and template code for the viewer?
def test_chunks_get_grader_key_and_category():
    data = build_viewer_data([chunk("Annex I – B_05.01.0090"), chunk("Article 2", unit_type="article")], 43, "x.pdf")

    column, article = data["chunks"]
    assert (column["grader_key"], column["category"], column["template"]) == ("col:B_05.01.0090", "annex_column", "B_05.01")
    assert (article["grader_key"], article["category"]) == ("art:2", "article")
    assert data["problems"] == []


# Is the template of a chunk found for any code: B_05.01, C_01.00 and the Pillar 3 EU OV1?
def test_template_code_is_generic():
    data = build_viewer_data([chunk("Annex I – C_01.00.0010"), chunk("Template EU OV1"), chunk("Annex II")], 43, "x.pdf")

    assert [row["template"] for row in data["chunks"]] == ["C_01.00", "EU-OV1", None]
    assert data["chunks"][1]["grader_key"] == "tpl:EU-OV1"


# Do two parts of one unit count as one unit, but as two chunks?
def test_parts_of_one_unit_count_once():
    data = build_viewer_data([chunk("Annex II", part=1), chunk("Annex II", part=2)], 43, "x.pdf")

    assert (data["chunk_count"], data["unit_count"]) == (2, 1)


# Is the data embedded so that chunk text with "</script>" cannot break the page?
def test_html_embeds_data_safely():
    data = build_viewer_data([chunk("Article 1", unit_type="article", text="a </script> b")], 43, "x.pdf")

    html = render_html(data)

    embedded = html.split('<script id="viewer-data" type="application/json">', 1)[1].split("</script>", 1)[0]
    assert json.loads(embedded)["chunks"][0]["text"] == "a </script> b"
    assert "./pages/page_" in html


# --- page file names ------------------------------------------------------------------

# Do pages 1, 99, 100 and 144 get the names that render_pages_info writes and the viewer loads?
def test_page_names_have_at_least_two_digits():
    assert [page_filename(n) for n in (1, 99, 100, 144)] == ["page_01.png", "page_99.png", "page_100.png", "page_144.png"]
    assert "pattern.format(index + 1)" in RENDER_SCRIPT and PAGE_PATTERN.format(100) == "page_100.png"

    data = build_viewer_data([chunk("Article 1", unit_type="article")], 100, "x.pdf")
    assert (data["page_urls"][0], data["page_urls"][99]) == ("./pages/page_01.png", "./pages/page_100.png")


# --- verify_server --------------------------------------------------------------------

PDF = b"%PDF-1.4 tiny test file"


def row(doc_id, doc_type="delegated_regulation", status="active"):
    return {"id": doc_id, "doc_type": doc_type, "status": status, "title": f"Title {doc_id}", "language": "EN",
            "pages": 100, "version_date": "2025-01-01", "sha256": verify_server.hashlib.sha256(PDF).hexdigest()}


ROWS = [row("32025R0301_EN"), row("32024R2956_EN", "implementing_regulation"), row("32022R2554_EN", "regulation"),
        row("02023R1114-20240109_EN", "consolidated"), row("OLD_EN", status="inactive"), row("GUIDE_EN", "guideline"),
        row("MARISK_DE", "circular"), row("CORR_EN", "corrigendum")]


def client(tmp_path, monkeypatch, runner=None):
    """A test client with a fake source, a fake pipeline and fake page rendering (100 pages)."""
    downloads = []
    source = verify_server.DocumentSource("supabase", lambda: ROWS, lambda doc_id: downloads.append(doc_id) or PDF)

    def fake_render(pdf_path, pages_dir, force=False):
        pages_dir.mkdir(parents=True, exist_ok=True)
        (pages_dir / page_filename(100)).write_bytes(b"\x89PNG fake")
        return {"page_count": 100, "rendered": 100, "sizes": [[595.0, 842.0]] * 100}

    monkeypatch.setattr(verify_server, "render_pages_info", fake_render)
    article = chunk("Article 1", unit_type="article")
    footer = ElementTrace(0, 3, "page_footer", "EN", "enacting_terms", "page footer", [], [], [])
    body = ElementTrace(1, 3, "text", "Some text.", "enacting_terms", None, ["article#001"], [article.chunk_id], [])
    trace = PipelineTrace("delegated_regulation", [article], [footer, body])
    monkeypatch.setattr(verify_server, "run_docling", runner or (lambda *_: trace))
    return TestClient(verify_server.create_app(lambda: source, tmp_path)), downloads


# Does the list keep only active documents with a pipeline (no corrigendum), sorted by doc type and id?
def test_document_list_filters_and_sorts(tmp_path, monkeypatch):
    api, _ = client(tmp_path, monkeypatch)

    body = api.get("/api/documents").json()

    assert body["source"] == "supabase"
    assert [(d["id"], d["cached"]) for d in body["documents"]] == [
        ("MARISK_DE", False), ("02023R1114-20240109_EN", False), ("32025R0301_EN", False), ("GUIDE_EN", False),
        ("32024R2956_EN", False), ("32022R2554_EN", False)]


# Are Docling elements kept per doc type in out/parsed/docling/<doc_type>/<id>/?
def test_docling_elements_path(tmp_path):
    def path(document):
        return verify_server.docling_elements_path(document, tmp_path / "docling")

    assert path(row("32024R2956_EN", "implementing_regulation")) == (
        tmp_path / "docling" / "implementing_regulation" / "32024R2956_EN" / "elements.jsonl")
    assert path(row("32022R2554_EN", "regulation")) == tmp_path / "docling" / "regulation" / "32022R2554_EN" / "elements.jsonl"
    assert path(row("02023R1114-20240109_EN", "consolidated")) == (
        tmp_path / "docling" / "consolidated" / "02023R1114-20240109_EN" / "elements.jsonl")


# Does processing return the viewer data with server page URLs, cache the result and serve page 100?
def test_process_returns_chunks_and_serves_pages(tmp_path, monkeypatch):
    api, downloads = client(tmp_path, monkeypatch)

    data = api.post("/api/documents/32025R0301_EN/process").json()
    again = api.post("/api/documents/32025R0301_EN/process")

    assert (data["chunk_count"], data["problems"]) == (1, [])
    assert [(e["position"], e["drop_reason"]) for e in data["elements"]] == [(0, "page footer"), (1, None)]
    assert data["page_urls"][99] == "/api/documents/32025R0301_EN/pages/100.png"
    assert set(data["timing"]) == {"download_s", "parse_chunk_s", "render_s", "total_s"}
    assert again.status_code == 200 and downloads == ["32025R0301_EN"]  # the second run uses source.pdf
    assert {d["id"]: d["cached"] for d in api.get("/api/documents").json()["documents"]}["32025R0301_EN"] is True
    assert api.get(data["page_urls"][99]).content == b"\x89PNG fake"
    assert api.get("/api/documents/32025R0301_EN/pages/7.png").status_code == 404


# Are unknown documents and parser failures clean JSON errors instead of a crash?
def test_process_errors_are_json(tmp_path, monkeypatch):
    def fail(*_):
        raise ValueError("sections not found: recitals")

    api, _ = client(tmp_path, monkeypatch, runner=fail)

    assert api.post("/api/documents/OLD_EN/process").status_code == 404
    failed = api.post("/api/documents/32025R0301_EN/process")
    assert failed.status_code == 422 and "sections not found" in failed.json()["detail"]


# Does the server page start in interactive mode, while compare.html stays static?
def test_index_is_interactive(tmp_path, monkeypatch):
    api, _ = client(tmp_path, monkeypatch)

    assert "window.__INTERACTIVE__ = true;" in api.get("/").text
    assert "window.__INTERACTIVE__ = false;" in render_html(build_viewer_data([chunk("Article 1", unit_type="article")], 1, "x.pdf"))


# Does setup/.env load missing API keys without overriding set ones?
def test_env_file_does_not_override(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text(
        '# comment\nGATEWAY_KEY="from file"\nexport SUPABASE_API_KEY=from-file\n'
        'DOCS_URL=https://ignored.example.test\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("GATEWAY_KEY", "set")
    monkeypatch.delenv("SUPABASE_API_KEY", raising=False)
    monkeypatch.delenv("DOCS_URL", raising=False)

    assert verify_server.load_env_file(env) == ["SUPABASE_API_KEY"]
    assert verify_server.os.environ["GATEWAY_KEY"] == "set"
    assert verify_server.os.environ["SUPABASE_API_KEY"] == "from-file"
    assert "DOCS_URL" not in verify_server.os.environ


# Is the page a pure viewer, without review, flag, note or export controls?
def test_viewer_has_no_review_controls():
    html = render_html(build_viewer_data([chunk("Article 1", unit_type="article")], 1, "x.pdf"))

    assert "<title>PDF & Chunk Viewer · 32024R2956_EN</title>" in html
    for control in ("Export Review", "Import", "Flagged", "Unchecked", "✓ Verify", "⚠ Flag", 'class="note"', "data-review"):
        assert control not in html
