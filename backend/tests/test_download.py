import hashlib
import json

import pytest

from compliance_search.clients.rest import database_api
from compliance_search.ingestion.downloading import download as download_module

URL = "https://example.supabase.co"


def document(documentId, docType="delegated_regulation", content=b"pdf"):
    return {
        "id": documentId,
        "doc_type": docType,
        "status": "active",
        "title": "Some regulation",
        "family_id": documentId.split("_")[0],
        "language": "EN",
        "version_date": "2024-10-23",
        "sha256": hashlib.sha256(content).hexdigest(),
    }


def use_fakes(monkeypatch, tmp_path, documents, failFor=None):
    monkeypatch.setattr(download_module, "PDF_FOLDER", tmp_path / "pdfs")
    monkeypatch.setattr(download_module, "METADATA_FOLDER", tmp_path / "metadata")
    downloads = []

    def search(session, supabaseUrl, table, filters, *, columns="*", limit=None, offset=None, timeout=30):
        assert table == "documents"
        assert filters == {"status": "eq.active"}
        assert columns == "*"
        return documents[offset:offset + limit]

    def download(session, supabaseUrl, documentId, **kwargs):
        if documentId == failFor:
            raise RuntimeError("storage not reachable")
        downloads.append(documentId)
        return b"pdf"

    monkeypatch.setattr(database_api, "search_table_rows", search)
    monkeypatch.setattr(download_module, "download_pdf", download)
    return downloads


@pytest.mark.parametrize("count", [0, 4, 5])
def test_active_documents_keep_the_filter_and_order_across_pages(monkeypatch, tmp_path, count):
    # With two rows per page, four documents require a final empty page.
    monkeypatch.setattr(database_api, "PAGE_SIZE", 2)
    documents = [document(f"DOC{number}_EN") for number in range(count)]
    use_fakes(monkeypatch, tmp_path, documents)

    assert download_module.load_active_documents(None, URL) == documents


def test_active_documents_are_written_into_their_class_folder_with_metadata(monkeypatch, tmp_path):
    use_fakes(monkeypatch, tmp_path, [document("32025R0301_EN"), document("RS-06-2024-BA_DE", "circular")])

    result = download_module.save_documents_locally(None, URL)

    assert (tmp_path / "pdfs/delegated_regulation/32025R0301_EN.pdf").read_bytes() == b"pdf"
    assert (tmp_path / "pdfs/circular/RS-06-2024-BA_DE.pdf").exists()
    metadata = json.loads((tmp_path / "metadata/32025R0301_EN.json").read_text(encoding="utf-8"))
    assert metadata["doc_type"] == "delegated_regulation"
    assert result["downloaded"] == 2


def test_unchanged_pdfs_are_not_downloaded_again(monkeypatch, tmp_path):
    downloads = use_fakes(monkeypatch, tmp_path, [document("32025R0301_EN")])
    existing = tmp_path / "pdfs/delegated_regulation/32025R0301_EN.pdf"
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"pdf")

    result = download_module.save_documents_locally(None, URL)

    assert downloads == []
    assert result["unchanged"] == 1


def test_pdfs_of_documents_that_are_no_longer_active_are_removed(monkeypatch, tmp_path):
    use_fakes(monkeypatch, tmp_path, [document("32025R0301_EN")])
    old = tmp_path / "pdfs/delegated_regulation/OLD_EN.pdf"
    old.parent.mkdir(parents=True)
    old.write_bytes(b"old")

    result = download_module.save_documents_locally(None, URL)

    assert not old.exists()
    assert result["removed"] == 1


def test_a_failing_download_is_reported_and_the_others_continue(monkeypatch, tmp_path, capsys):
    use_fakes(monkeypatch, tmp_path, [document("BROKEN_EN"), document("GOOD_EN")], failFor="BROKEN_EN")

    result = download_module.save_documents_locally(None, URL)

    assert result["failed"] == 1
    assert result["downloaded"] == 1
    assert "BROKEN_EN" in capsys.readouterr().out


# Does the nightly sync get the Docling doc types (circulars too) and skip the others?
def test_in_memory_download_keeps_the_docling_doc_types(monkeypatch, tmp_path):
    documents = [document("32022R2554_EN", "regulation"), document("32025R0301_EN", "delegated_regulation"),
                 document("32024R2956_EN", "implementing_regulation"),
                 document("02023R1114-20240109_EN", "consolidated"), document("EBA_EN", "guideline"),
                 document("RS-06-2024-BA_DE", "circular"),
                 document("CORR_EN", "corrigendum")]
    downloads = use_fakes(monkeypatch, tmp_path, documents)

    loaded = list(download_module.fetch_active_documents(None, URL))

    expected = ["32022R2554_EN", "32025R0301_EN", "32024R2956_EN", "02023R1114-20240109_EN",
                "EBA_EN", "RS-06-2024-BA_DE"]
    assert [item.metadata["id"] for item in loaded] == expected
    assert downloads == expected
