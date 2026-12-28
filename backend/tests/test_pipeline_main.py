"""The nightly ingestion pipeline, using a small document and no external services."""
import hashlib
from unittest.mock import Mock

import pytest
from docling.datamodel.base_models import ConversionStatus

from compliance_search.clients.rest.general_rest_api import RestApiHTTPError, RestApiTimeoutError
from compliance_search.ingestion.chunking import chunk_documents as chunking
from compliance_search.ingestion.indexing import store_chunks
from compliance_search.ingestion.models.documents import ParsedDocument
from compliance_search.ingestion.parsing import parse_documents as parsing, parser
from compliance_search.ingestion.sync import refresh_search_data as refresh, update_chunks as update
from compliance_search.ingestion.verification import verify_server


def element(text, label="text", page=1, marker=None):
    result = {"label": label, "page": page, "pages": [page], "text": text}
    if marker is not None:
        result["marker"] = marker
    return result


# A delegated regulation with one recital and one article
ELEMENTS = [
    element("COMMISSION DELEGATED REGULATION (EU) 2025/301", "section_header"),
    element("of 23 October 2024", "section_header"),
    element("THE EUROPEAN COMMISSION,"), element("Whereas:"),
    element("It is necessary.", "list_item", marker="(1)"),
    element("HAS ADOPTED THIS REGULATION:"),
    element("Article 1", "section_header"), element("Subject matter"),
    element("This Regulation lays down rules."),
    element("This Regulation shall be binding in its entirety and directly applicable in all Member States.", page=2),
    element("Done at Brussels, 23 October 2024.", page=2),
]
METADATA = {"id": "32025R0301_EN", "family_id": "32025R0301", "version_date": "2024-10-23",
            "language": "EN", "doc_type": "delegated_regulation", "title": "Delegated Regulation (EU) 2025/301"}


# Does chunk_document cut the recital and the article, with the metadata of the document API?
def test_chunk_document():
    chunks = chunking.chunk_document(ParsedDocument(metadata=METADATA, elements=ELEMENTS))

    assert [chunk.label for chunk in chunks] == ["Recital 1", "Article 1"]
    assert {chunk.document_id for chunk in chunks} == {"32025R0301_EN"}
    assert chunks[0].embedding_text.startswith("Delegated Regulation (EU) 2025/301")


# Does chunk_document fill metadata missing from the API from the document header?
def test_chunk_document_infers_missing_metadata():
    chunks = chunking.chunk_document(ParsedDocument(
        metadata={"id": "32025R0301_EN", "doc_type": "delegated_regulation", "title": None}, elements=ELEMENTS))

    assert (chunks[0].family_id, chunks[0].version, chunks[0].language) == ("32025R0301", "2024-10-23", "EN")


# Does chunk_documents yield the chunks of every document, and chunk_document fail without units?
def test_chunk_documents():
    other = {**METADATA, "id": "32025R0301_DE", "language": "DE"}
    documents = [ParsedDocument(metadata=METADATA, elements=ELEMENTS), ParsedDocument(metadata=other, elements=ELEMENTS)]

    chunks = list(chunking.chunk_documents(documents))

    assert [chunk.document_id for chunk in chunks] == ["32025R0301_EN"] * 2 + ["32025R0301_DE"] * 2
    with pytest.raises(ValueError, match="no recitals, articles, annexes, guideline paragraphs or circular"):
        chunking.chunk_document(ParsedDocument(metadata=METADATA, elements=ELEMENTS[:2]))


def test_viewer_reuses_elements_from_the_parse_command(monkeypatch, tmp_path):
    pdf = tmp_path / "pdfs" / METADATA["doc_type"] / f"{METADATA['id']}.pdf"
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(b"%PDF")
    pdf_hash = hashlib.sha256(pdf.read_bytes()).hexdigest()
    monkeypatch.setattr(parsing, "REPOSITORY_ROOT", tmp_path)
    monkeypatch.setattr(parsing, "SOURCE_ROOT", tmp_path / "pdfs")
    monkeypatch.setattr(parsing, "OUTPUT_FOLDER", tmp_path / "parsed")
    monkeypatch.setattr(verify_server, "DOCLING_ROOT", parsing.OUTPUT_FOLDER)
    monkeypatch.setattr(parsing, "parse_pdf", Mock(return_value=ELEMENTS))
    parse = Mock(return_value=ELEMENTS)
    monkeypatch.setattr(parser, "parse_pdf", parse)

    parsing.main()
    cached = verify_server.run_docling(METADATA, pdf, pdf_hash, force=False)
    parse.assert_not_called()

    # Output from an older parser has no source hash and needs one fresh parse.
    verify_server.docling_elements_path(METADATA).with_name("source.sha256").unlink()
    verify_server.run_docling(METADATA, pdf, pdf_hash, force=False)
    parse.assert_called_once_with(pdf)

    fresh = verify_server.run_docling(METADATA, pdf, pdf_hash, force=True)
    assert parse.call_count == 2
    assert cached.chunks == fresh.chunks
    assert [chunk.label for chunk in cached.chunks] == ["Recital 1", "Article 1"]


@pytest.mark.parametrize("with_hash", [True, False])
def test_changed_pdf_is_reparsed_even_after_a_failed_refresh(monkeypatch, tmp_path, with_hash):
    monkeypatch.setattr(verify_server, "DOCLING_ROOT", tmp_path / "parsed")
    render = Mock(return_value={"page_count": 2, "sizes": [[595, 842]] * 2})
    monkeypatch.setattr(verify_server, "render_pages_info", render)
    changed = [{**el, "text": el["text"].replace("lays down rules", "sets new rules")} for el in ELEMENTS]
    parse = Mock(side_effect=[ELEMENTS, ValueError("partial conversion"), changed])
    monkeypatch.setattr(parser, "parse_pdf", parse)
    download = Mock(side_effect=[b"%PDF-old", b"%PDF-new", b"%PDF-new", b"%PDF-new"])
    source = verify_server.DocumentSource("test", lambda: [], download)

    def process(pdf):
        doc = {**METADATA, "sha256": hashlib.sha256(pdf).hexdigest() if with_hash else None}
        return verify_server.process_document(source, doc, tmp_path)

    process(b"%PDF-old")
    with pytest.raises(ValueError, match="partial conversion"):
        process(b"%PDF-new")
    refreshed = process(b"%PDF-new")
    assert render.call_args.args[2] is True
    assert "sets new rules" in refreshed["chunks"][-1]["text"]
    assert process(b"%PDF-new")["chunks"] == refreshed["chunks"]
    assert download.call_count == (2 if with_hash else 4)
    assert parse.call_count == 3


@pytest.fixture
def pipeline(monkeypatch, fake_ingestion_services):
    """Run all four stages, substituting only the external services and PDF parser."""
    services = fake_ingestion_services
    services.rows.append(METADATA)
    monkeypatch.setattr(parsing, "create_converter", Mock())
    monkeypatch.setattr(parsing, "parse_pdf_bytes", lambda pdf, *, converter: ELEMENTS)
    return services.rows, services.save, services.delete


def test_update_chunks_skips_unsupported_types_without_failing(pipeline):
    rows, save, _ = pipeline
    rows.insert(0, {"id": "OTHER", "doc_type": "unsupported"})

    report = update.update_chunks("https://example.test", "database-key", "gateway-key")

    assert [row["label"] for call in save.call_args_list for row in call.args[3]] == [
        "Recital 1", "Article 1",
    ]
    assert report["chunks"]["documents_failed"] == 0
    assert report["chunks"]["chunks_stored"] == 2


@pytest.mark.parametrize("stage", ["download", "parse", "chunk"])
def test_failed_document_is_reported_after_indexing_the_next_one(stage, pipeline, monkeypatch, capsys):
    rows, save, delete = pipeline
    rows.insert(0, {**METADATA, "id": "BROKEN"})
    stored = {"previous": {"document_id": "BROKEN", "text_hash": "old"}}
    monkeypatch.setattr(store_chunks, "load_stored_chunks", lambda *_: stored)

    if stage == "download":
        monkeypatch.setattr(update, "download_pdf", Mock(side_effect=[OSError("offline"), b"good"]))
    elif stage == "parse":
        monkeypatch.setattr(parsing, "parse_pdf_bytes", Mock(side_effect=[ValueError("bad PDF"), ELEMENTS]))
    else:
        monkeypatch.setattr(parsing, "parse_pdf_bytes", Mock(side_effect=[ELEMENTS[:2], ELEMENTS]))

    with pytest.raises(RuntimeError, match=f"{stage}=1"):
        update.update_chunks("https://example.test", "database-key")

    assert f"could not {stage} BROKEN" in capsys.readouterr().out
    assert [
        row["document_id"]
        for call in save.call_args_list
        for row in call.args[3]
    ] == [METADATA["id"]] * 2
    delete.assert_not_called()


@pytest.mark.parametrize("response, message", [
    (RestApiTimeoutError("No response from the REST API within 30 seconds."), "No response"),
    (RestApiHTTPError("REST API request failed with HTTP 404."), "HTTP 404"),  # unknown document id
    (b"", "hash does not match"),
])
def test_failed_pdf_download_is_reported_and_keeps_the_index(
    response, message, fake_ingestion_services, document_row, capsys
):
    services = fake_ingestion_services
    services.rows.append(document_row)
    services.download.side_effect = [response]

    with pytest.raises(RuntimeError, match="update failed"):
        update.update_chunks("https://example.test", "database-key")

    output = capsys.readouterr().out
    assert "could not process 32025R0301_EN" in output and message in output
    services.save.assert_not_called()
    services.delete.assert_not_called()


def test_partial_conversion_preserves_indexed_chunks_and_reports_parse_failure(
    pipeline, fake_docling, blank_pdf, monkeypatch, capsys
):
    _, save, delete = pipeline
    stored = {"previous": {"document_id": METADATA["id"], "text_hash": "old"}}
    monkeypatch.setattr(store_chunks, "load_stored_chunks", lambda *_: stored)
    monkeypatch.setattr(update, "download_pdf", lambda *_: blank_pdf)
    monkeypatch.setattr(parsing, "create_converter", parser.create_converter)
    monkeypatch.setattr(parsing, "parse_pdf_bytes", parser.parse_pdf_bytes)
    fake_docling.return_value = Mock(
        status=ConversionStatus.PARTIAL_SUCCESS, errors=[Mock(error_message="page 2 failed")])

    with pytest.raises(RuntimeError, match="parse=1"):
        update.update_chunks("https://example.test", "database-key")

    assert "partial_success" in capsys.readouterr().out
    save.assert_not_called()
    delete.assert_not_called()


def test_chunk_command_counts_failures_from_all_stages(pipeline, monkeypatch, capsys):
    rows, save, _ = pipeline
    rows.extend({**METADATA, "id": doc_id} for doc_id in ["BAD_PDF", "NO_UNITS", "DB_ERROR"])
    monkeypatch.setattr(update, "download_pdf", Mock(side_effect=[OSError("offline"), b"a", b"b", b"c"]))
    parse = Mock(side_effect=[ValueError("Docling found no text"), ELEMENTS[:2], ELEMENTS])
    monkeypatch.setattr(parsing, "parse_pdf_bytes", parse)
    save.side_effect = RuntimeError("write failed")
    monkeypatch.setenv("SUPABASE_API_KEY", "database-key")

    assert update.main([]) == 1
    output = capsys.readouterr().out
    assert "Chunk update failed for 4 documents" in output
    for stage in ("download", "parse", "chunk", "index"):
        assert f"{stage}=1" in output


def test_nightly_refresh_fails_even_when_no_download_succeeds(pipeline, monkeypatch):
    rows, save, delete = pipeline
    rows.append({**METADATA, "id": "ALSO_BROKEN"})
    monkeypatch.setenv("GATEWAY_KEY", "gateway-key")
    monkeypatch.setenv("SUPABASE_API_KEY", "database-key")
    monkeypatch.setattr(refresh, "sync_documents", lambda *_: {})
    monkeypatch.setattr(update, "download_pdf", Mock(side_effect=OSError("offline")))

    with pytest.raises(RuntimeError, match="download=2"):
        refresh.refresh_search_data()

    save.assert_not_called()
    delete.assert_not_called()


def test_indexing_failure_alone_fails_the_refresh(pipeline):
    _, save, _ = pipeline
    save.side_effect = RuntimeError("write failed")

    with pytest.raises(RuntimeError, match="index=1"):
        update.update_chunks("https://example.test", "database-key")
