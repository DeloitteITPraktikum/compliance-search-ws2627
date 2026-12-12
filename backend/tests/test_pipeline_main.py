"""The nightly ingestion pipeline, using a small document and no external services."""
import pytest

from compliance_search.ingestion.models.documents import DownloadedDocument, ParsedDocument
from compliance_search.ingestion.chunking import main as chunking_main
from compliance_search.ingestion.parsing import main as parsing_main
from compliance_search.ingestion.sync import update_chunks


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


# Does parseDocument hand the PDF bytes to Docling and keep the metadata?
def test_parse_document_uses_docling(monkeypatch):
    calls = []
    monkeypatch.setattr(parsing_main, "parse_pdf_bytes", lambda pdf_bytes: calls.append(pdf_bytes) or ELEMENTS)

    parsed = parsing_main.parseDocument(DownloadedDocument(metadata=METADATA, pdf_bytes=b"%PDF"))

    assert calls == [b"%PDF"]
    assert (parsed.metadata, parsed.elements) == (METADATA, ELEMENTS)


# Does parseDocuments report a failing document and go on with the next one?
def test_parse_documents_skips_failures(monkeypatch, capsys):
    def parse(pdf_bytes):
        if pdf_bytes == b"bad":
            raise RuntimeError("broken PDF")
        return ELEMENTS

    monkeypatch.setattr(parsing_main, "parse_pdf_bytes", parse)
    documents = [DownloadedDocument(metadata={"id": "BAD"}, pdf_bytes=b"bad"),
                 DownloadedDocument(metadata=METADATA, pdf_bytes=b"%PDF")]

    parsed = list(parsing_main.parseDocuments(documents))

    assert [document.metadata["id"] for document in parsed] == ["32025R0301_EN"]
    assert "could not parse BAD: broken PDF" in capsys.readouterr().out


# Does parseDocument fail when Docling finds no text?
def test_parse_document_without_elements_fails(monkeypatch):
    monkeypatch.setattr(parsing_main, "parse_pdf_bytes", lambda pdf_bytes: [])

    with pytest.raises(ValueError, match="no text"):
        parsing_main.parseDocument(DownloadedDocument(metadata=METADATA, pdf_bytes=b"%PDF"))


# Does chunkDocument cut the recital and the article, with the metadata of the document API?
def test_chunk_document():
    chunks = chunking_main.chunkDocument(ParsedDocument(metadata=METADATA, elements=ELEMENTS))

    assert [chunk.label for chunk in chunks] == ["Recital 1", "Article 1"]
    assert {chunk.document_id for chunk in chunks} == {"32025R0301_EN"}
    assert chunks[0].embedding_text.startswith("Delegated Regulation (EU) 2025/301")


# Does chunkDocument fill metadata missing from the API from the document header?
def test_chunk_document_infers_missing_metadata():
    chunks = chunking_main.chunkDocument(ParsedDocument(
        metadata={"id": "32025R0301_EN", "doc_type": "delegated_regulation", "title": None}, elements=ELEMENTS))

    assert (chunks[0].family_id, chunks[0].version, chunks[0].language) == ("32025R0301", "2024-10-23", "EN")


# Does chunkDocuments yield the chunks of every document, and chunkDocument fail without units?
def test_chunk_documents():
    other = {**METADATA, "id": "32025R0301_DE", "language": "DE"}
    documents = [ParsedDocument(metadata=METADATA, elements=ELEMENTS), ParsedDocument(metadata=other, elements=ELEMENTS)]

    chunks = list(chunking_main.chunkDocuments(documents))

    assert [chunk.document_id for chunk in chunks] == ["32025R0301_EN"] * 2 + ["32025R0301_DE"] * 2
    with pytest.raises(ValueError, match="no recitals, articles, annexes, guideline paragraphs or circular"):
        chunking_main.chunkDocument(ParsedDocument(metadata=METADATA, elements=ELEMENTS[:2]))


def test_update_chunks_passes_parsed_document_to_indexing(monkeypatch):
    document = DownloadedDocument(metadata=METADATA, pdf_bytes=b"%PDF")
    monkeypatch.setattr(update_chunks, "createDatabaseSession", lambda key: "session")
    monkeypatch.setattr(update_chunks, "createOpenAIClient", lambda apiKey: "client")
    monkeypatch.setattr(update_chunks, "fetchActiveDocuments", lambda session, url: [document])
    monkeypatch.setattr(parsing_main, "parse_pdf_bytes", lambda pdf: ELEMENTS)

    def index(session, url, client, chunks):
        assert (session, url, client) == ("session", "https://example.test", "client")
        assert [chunk.label for chunk in chunks] == ["Recital 1", "Article 1"]
        return {"documents_failed": 0, "chunks_stored": 2}

    monkeypatch.setattr(update_chunks, "updateAllChunks", index)
    report = update_chunks.updateChunks("https://example.test", "database-key", "gateway-key")

    assert report == {"chunks": {"documents_failed": 0, "chunks_stored": 2}}


def test_update_chunks_fails_when_indexing_reports_a_failure(monkeypatch):
    monkeypatch.setattr(update_chunks, "createDatabaseSession", lambda key: None)
    monkeypatch.setattr(update_chunks, "createOpenAIClient", lambda apiKey: None)
    monkeypatch.setattr(update_chunks, "fetchActiveDocuments", lambda session, url: [])
    monkeypatch.setattr(update_chunks, "updateAllChunks", lambda *args: {"documents_failed": 1})

    with pytest.raises(RuntimeError, match="Chunk update failed"):
        update_chunks.updateChunks("https://example.test", "database-key")
