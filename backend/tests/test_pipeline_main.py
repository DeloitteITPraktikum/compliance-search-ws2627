"""The nightly ingestion pipeline, using a small document and no external services."""
from unittest.mock import Mock

import pytest

from compliance_search.ingestion.chunking import chunk_documents as chunking
from compliance_search.ingestion.downloading import download
from compliance_search.ingestion.indexing import store_chunks
from compliance_search.ingestion.models.documents import DownloadedDocument, ParsedDocument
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


# Does parse_document hand the PDF bytes to Docling and keep the metadata?
def test_parse_document_uses_docling(monkeypatch):
    calls = []
    monkeypatch.setattr(parsing, "parse_pdf_bytes", lambda pdf_bytes: calls.append(pdf_bytes) or ELEMENTS)

    parsed = parsing.parse_document(DownloadedDocument(metadata=METADATA, pdf_bytes=b"%PDF"))

    assert calls == [b"%PDF"]
    assert (parsed.metadata, parsed.elements) == (METADATA, ELEMENTS)


# Does parse_documents report a failing document and go on with the next one?
def test_parse_documents_skips_failures(monkeypatch, capsys):
    def parse(pdf_bytes):
        if pdf_bytes == b"bad":
            raise RuntimeError("broken PDF")
        return ELEMENTS

    monkeypatch.setattr(parsing, "parse_pdf_bytes", parse)
    documents = [DownloadedDocument(metadata={"id": "BAD"}, pdf_bytes=b"bad"),
                 DownloadedDocument(metadata=METADATA, pdf_bytes=b"%PDF")]

    parsed = list(parsing.parse_documents(documents))

    assert [document.metadata["id"] for document in parsed] == ["32025R0301_EN"]
    assert "could not parse BAD: broken PDF" in capsys.readouterr().out


# Does parse_document fail when Docling finds no text?
def test_parse_document_without_elements_fails(monkeypatch):
    monkeypatch.setattr(parsing, "parse_pdf_bytes", lambda pdf_bytes: [])

    with pytest.raises(ValueError, match="no text"):
        parsing.parse_document(DownloadedDocument(metadata=METADATA, pdf_bytes=b"%PDF"))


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
    monkeypatch.setattr(verify_server, "DOCLING_ROOT", tmp_path)
    parse = Mock(return_value=ELEMENTS)
    monkeypatch.setattr(parser, "parse_pdf", parse)
    pdf = tmp_path / "example.pdf"

    fresh = verify_server.run_docling(METADATA, pdf, force=True)
    cached = verify_server.run_docling(METADATA, pdf, force=False)

    parse.assert_called_once_with(pdf)
    assert cached.chunks == fresh.chunks
    assert [chunk.label for chunk in cached.chunks] == ["Recital 1", "Article 1"]


@pytest.fixture
def pipeline(monkeypatch):
    """Run all four stages, substituting only the external services and PDF parser."""
    rows = [METADATA]
    monkeypatch.setattr(update, "create_database_session", lambda key: None)
    monkeypatch.setattr(update, "create_openai_client", lambda apiKey: None)
    monkeypatch.setattr(download, "load_active_documents", lambda *_: rows)
    monkeypatch.setattr(download, "download_pdf", lambda session, url, doc_id: doc_id.encode())
    monkeypatch.setattr(parsing, "parse_pdf_bytes", lambda pdf: ELEMENTS)
    monkeypatch.setattr(store_chunks, "load_document_statuses", lambda *_: {row["id"]: "active" for row in rows})
    monkeypatch.setattr(store_chunks, "load_stored_chunks", lambda *_: {})
    monkeypatch.setattr(store_chunks, "create_embeddings", lambda client, texts: [[0.1] for _ in texts])
    insert, delete = Mock(), Mock()
    monkeypatch.setattr(store_chunks, "insert_table_row", insert)
    monkeypatch.setattr(store_chunks, "delete_table_row", delete)
    return rows, insert, delete


def test_update_chunks_skips_unsupported_types_without_failing(pipeline):
    rows, insert, _ = pipeline
    rows.insert(0, {"id": "OTHER", "doc_type": "unsupported"})

    report = update.update_chunks("https://example.test", "database-key", "gateway-key")

    assert [call.args[3]["label"] for call in insert.call_args_list] == ["Recital 1", "Article 1"]
    assert report["chunks"]["documents_failed"] == 0
    assert report["chunks"]["chunks_stored"] == 2


@pytest.mark.parametrize("stage", ["download", "parse", "chunk"])
def test_failed_document_is_reported_after_indexing_the_next_one(stage, pipeline, monkeypatch, capsys):
    rows, insert, delete = pipeline
    rows.insert(0, {**METADATA, "id": "BROKEN"})
    stored = {"previous": {"document_id": "BROKEN", "text_hash": "old"}}
    monkeypatch.setattr(store_chunks, "load_stored_chunks", lambda *_: stored)

    if stage == "download":
        monkeypatch.setattr(download, "download_pdf", Mock(side_effect=[OSError("offline"), b"good"]))
    elif stage == "parse":
        monkeypatch.setattr(parsing, "parse_pdf_bytes", Mock(side_effect=[ValueError("bad PDF"), ELEMENTS]))
    else:
        monkeypatch.setattr(parsing, "parse_pdf_bytes", Mock(side_effect=[ELEMENTS[:2], ELEMENTS]))

    with pytest.raises(RuntimeError, match=f"{stage}=1"):
        update.update_chunks("https://example.test", "database-key")

    assert f"could not {stage} BROKEN" in capsys.readouterr().out
    assert [call.args[3]["document_id"] for call in insert.call_args_list] == [METADATA["id"]] * 2
    delete.assert_not_called()


def test_chunk_command_counts_failures_from_all_stages(pipeline, monkeypatch, capsys):
    rows, insert, _ = pipeline
    rows.extend({**METADATA, "id": doc_id} for doc_id in ["BAD_PDF", "NO_UNITS", "DB_ERROR"])
    monkeypatch.setattr(download, "download_pdf", Mock(side_effect=[OSError("offline"), b"a", b"b", b"c"]))
    monkeypatch.setattr(parsing, "parse_pdf_bytes", Mock(side_effect=[[], ELEMENTS[:2], ELEMENTS]))
    insert.side_effect = RuntimeError("write failed")
    monkeypatch.setenv("SUPABASE_URL", "https://example.test")
    monkeypatch.setenv("SUPABASE_API_KEY", "database-key")

    assert update.main() == 1
    output = capsys.readouterr().out
    assert "Chunk update failed for 4 documents" in output
    for stage in ("download", "parse", "chunk", "index"):
        assert f"{stage}=1" in output


def test_nightly_refresh_fails_even_when_no_download_succeeds(pipeline, monkeypatch):
    rows, insert, delete = pipeline
    rows.append({**METADATA, "id": "ALSO_BROKEN"})
    monkeypatch.setenv("GATEWAY_KEY", "gateway-key")
    monkeypatch.setenv("SUPABASE_API_KEY", "database-key")
    monkeypatch.setattr(refresh, "sync_documents", lambda *_: {})
    monkeypatch.setattr(download, "download_pdf", Mock(side_effect=OSError("offline")))

    with pytest.raises(RuntimeError, match="download=2"):
        refresh.refresh_search_data()

    insert.assert_not_called()
    delete.assert_not_called()


def test_indexing_failure_alone_fails_the_refresh(pipeline):
    _, insert, _ = pipeline
    insert.side_effect = RuntimeError("write failed")

    with pytest.raises(RuntimeError, match="index=1"):
        update.update_chunks("https://example.test", "database-key")
