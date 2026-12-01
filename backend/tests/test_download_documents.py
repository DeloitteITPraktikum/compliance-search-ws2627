import hashlib
import json

from compliance_search.index import download_documents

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


def useFakes(monkeypatch, tmp_path, documents, failFor=None):
    monkeypatch.setattr(download_documents, "ACTIVE_PDF_FOLDER", tmp_path / "pdfs" / "active")
    monkeypatch.setattr(download_documents, "METADATA_FOLDER", tmp_path / "metadata")
    downloads = []

    def search(session, supabaseUrl, table, filters, *, columns="*", limit=None, offset=None, timeout=30):
        assert table == "documents"
        assert filters == {"status": "eq.active"}
        return documents[offset:offset + limit]

    def download(session, supabaseUrl, documentId, **kwargs):
        if documentId == failFor:
            raise RuntimeError("storage not reachable")
        downloads.append(documentId)
        return b"pdf"

    monkeypatch.setattr(download_documents, "searchTableRows", search)
    monkeypatch.setattr(download_documents, "downloadPdf", download)
    return downloads


def test_active_documents_are_written_into_their_class_folder_with_metadata(monkeypatch, tmp_path):
    useFakes(monkeypatch, tmp_path, [document("32025R0301_EN"), document("RS-06-2024-BA_DE", "circular")])

    result = download_documents.downloadDocuments(None, URL)

    assert (tmp_path / "pdfs/active/delegated_regulation/32025R0301_EN.pdf").read_bytes() == b"pdf"
    assert (tmp_path / "pdfs/active/circular/RS-06-2024-BA_DE.pdf").exists()
    metadata = json.loads((tmp_path / "metadata/32025R0301_EN.json").read_text(encoding="utf-8"))
    assert metadata["doc_type"] == "delegated_regulation"
    assert result["downloaded"] == 2


def test_unchanged_pdfs_are_not_downloaded_again(monkeypatch, tmp_path):
    downloads = useFakes(monkeypatch, tmp_path, [document("32025R0301_EN")])
    existing = tmp_path / "pdfs/active/delegated_regulation/32025R0301_EN.pdf"
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"pdf")

    result = download_documents.downloadDocuments(None, URL)

    assert downloads == []
    assert result["unchanged"] == 1


def test_pdfs_of_documents_that_are_no_longer_active_are_removed(monkeypatch, tmp_path):
    useFakes(monkeypatch, tmp_path, [document("32025R0301_EN")])
    old = tmp_path / "pdfs/active/delegated_regulation/OLD_EN.pdf"
    old.parent.mkdir(parents=True)
    old.write_bytes(b"old")

    result = download_documents.downloadDocuments(None, URL)

    assert not old.exists()
    assert result["removed"] == 1


def test_a_failing_download_is_reported_and_the_others_continue(monkeypatch, tmp_path, capsys):
    useFakes(monkeypatch, tmp_path, [document("BROKEN_EN"), document("GOOD_EN")], failFor="BROKEN_EN")

    result = download_documents.downloadDocuments(None, URL)

    assert result["failed"] == 1
    assert result["downloaded"] == 1
    assert "BROKEN_EN" in capsys.readouterr().out
