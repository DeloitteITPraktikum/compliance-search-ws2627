"""parsing/main.py and chunking/main.py: the in-memory pipeline of the nightly sync."""
from unittest.mock import Mock

import pytest

from compliance_search.ingestion.models.documents import DownloadedDocument, ParsedDocument
from compliance_search.ingestion.chunking import main as chunking_main
from compliance_search.ingestion.parsing import main as parsing_main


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
    monkeypatch.setattr(parsing_main, "parse_pdf_bytes", lambda pdf_bytes, *, converter: calls.append(pdf_bytes) or ELEMENTS)

    parsed = parsing_main.parseDocument(DownloadedDocument(metadata=METADATA, pdf_bytes=b"%PDF"))

    assert calls == [b"%PDF"]
    assert (parsed.metadata, parsed.elements) == (METADATA, ELEMENTS)


# Does parseDocuments report a failing document and go on with the next one?
def test_parse_documents_skips_failures(monkeypatch, capsys):
    factory = Mock()
    monkeypatch.setattr(parsing_main, "create_converter", factory)

    def parse(pdf_bytes, *, converter):
        assert converter is factory.return_value
        if pdf_bytes == b"bad":
            raise RuntimeError("broken PDF")
        return ELEMENTS

    monkeypatch.setattr(parsing_main, "parse_pdf_bytes", parse)
    documents = [DownloadedDocument(metadata={"id": "BAD"}, pdf_bytes=b"bad"),
                 DownloadedDocument(metadata=METADATA, pdf_bytes=b"%PDF")]

    parsed = list(parsing_main.parseDocuments(documents))

    factory.assert_called_once()
    assert [document.metadata["id"] for document in parsed] == ["32025R0301_EN"]
    assert "could not parse BAD: broken PDF" in capsys.readouterr().out


# Does parseDocument fail when Docling finds no text?
def test_parse_document_without_elements_fails(monkeypatch):
    monkeypatch.setattr(parsing_main, "parse_pdf_bytes", lambda pdf_bytes, *, converter: [])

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


def test_local_parser_reuses_one_converter_per_run(monkeypatch, tmp_path):
    folder = tmp_path / "circular"
    folder.mkdir()
    for name in ("first.pdf", "second.pdf"):
        (folder / name).write_bytes(b"placeholder")
    monkeypatch.setattr(parsing_main, "SOURCE_ROOT", tmp_path)
    monkeypatch.setattr(parsing_main, "OUTPUT_FOLDER", tmp_path / "parsed")
    monkeypatch.setattr(parsing_main, "REPOSITORY_ROOT", tmp_path)
    factory = Mock(side_effect=[object(), object()])
    parse = Mock(return_value=ELEMENTS)
    monkeypatch.setattr(parsing_main, "create_converter", factory)
    monkeypatch.setattr(parsing_main, "parse_pdf", parse)

    parsing_main.main()
    parsing_main.main()

    first, second, third, fourth = [call.kwargs["converter"] for call in parse.call_args_list]
    assert first is second and third is fourth and first is not third
