"""Tests for parsing/parse_documents.py: parsing many documents, failures and the local command."""
from unittest.mock import Mock

import pytest

from compliance_search.ingestion.models.documents import DownloadedDocument
from compliance_search.ingestion.parsing import parse_documents as parsing

ELEMENTS = [{"index": 0, "label": "text", "page": 1, "pages": [1], "bbox": None, "text": "Scope"}]
METADATA = {"id": "32025R0301_EN", "doc_type": "delegated_regulation"}


@pytest.fixture
def fake_create_converter(monkeypatch):
    fake = Mock(side_effect=lambda: object())
    monkeypatch.setattr(parsing, "create_converter", fake)
    return fake


@pytest.fixture
def fake_parse_pdf_bytes(monkeypatch):
    fake = Mock(return_value=ELEMENTS)
    monkeypatch.setattr(parsing, "parse_pdf_bytes", fake)
    return fake


@pytest.fixture
def fake_parse_pdf(monkeypatch):
    fake = Mock(return_value=ELEMENTS)
    monkeypatch.setattr(parsing, "parse_pdf", fake)
    return fake


@pytest.fixture
def local_folder(monkeypatch, tmp_path):
    """Let the local command read and write below tmp_path."""
    monkeypatch.setattr(parsing, "REPOSITORY_ROOT", tmp_path)
    monkeypatch.setattr(parsing, "SOURCE_ROOT", tmp_path)
    monkeypatch.setattr(parsing, "OUTPUT_FOLDER", tmp_path / "parsed")
    (tmp_path / "circular").mkdir()
    return tmp_path


def test_parse_document_keeps_the_metadata(fake_parse_pdf_bytes):
    parsed = parsing.parse_document(DownloadedDocument(metadata=METADATA, pdf_bytes=b"%PDF"))

    fake_parse_pdf_bytes.assert_called_once_with(b"%PDF", converter=None)
    assert (parsed.metadata, parsed.elements) == (METADATA, ELEMENTS)


def test_failed_document_is_reported_and_the_next_one_is_parsed(
    fake_create_converter, fake_parse_pdf_bytes, capsys
):
    fake_parse_pdf_bytes.side_effect = [RuntimeError("broken PDF"), ELEMENTS]
    documents = [DownloadedDocument(metadata={"id": "BAD"}, pdf_bytes=b"bad"),
                 DownloadedDocument(metadata=METADATA, pdf_bytes=b"%PDF")]

    parsed = list(parsing.parse_documents(documents))

    fake_create_converter.assert_called_once()
    first, second = [call.kwargs["converter"] for call in fake_parse_pdf_bytes.call_args_list]
    assert first is second
    assert [document.metadata["id"] for document in parsed] == ["32025R0301_EN"]
    assert "could not parse BAD: broken PDF" in capsys.readouterr().out


def test_local_parser_reuses_one_converter_per_run(fake_create_converter, fake_parse_pdf, local_folder):
    for name in ("first.pdf", "second.pdf"):
        (local_folder / "circular" / name).write_bytes(b"placeholder")

    parsing.main()
    parsing.main()

    first, second, third, fourth = [call.kwargs["converter"] for call in fake_parse_pdf.call_args_list]
    assert first is second and third is fourth and first is not third


def test_failed_local_parse_removes_the_old_output(fake_create_converter, fake_parse_pdf, local_folder):
    (local_folder / "circular" / "broken.pdf").write_bytes(b"placeholder")
    output = parsing.elements_path("circular", "broken")
    parsing.write_elements(ELEMENTS, output, "old-hash")
    fake_parse_pdf.side_effect = ValueError("partial conversion")

    parsing.main()

    assert list(output.parent.iterdir()) == []
