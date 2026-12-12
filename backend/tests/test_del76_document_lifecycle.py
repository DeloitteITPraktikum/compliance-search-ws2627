"""DEL-76: document lifecycle integration test with simulated services."""

import hashlib
from types import SimpleNamespace
from unittest.mock import Mock

import requests

from compliance_search.ingestion.sync import (
    refresh_search_data as refresh,
    sync_documents as documents,
    update_chunks as update,
)
from compliance_search.ingestion.downloading import download
from compliance_search.ingestion.parsing import main as parsing
from compliance_search.ingestion.indexing import store_chunks as store
from compliance_search.query.retrieval import vector_search as search


def test_document_lifecycle(monkeypatch):
    url = "https://example.invalid"
    doc_id = "32025R0301_EN"

    remote = {}
    metadata = {}
    pdfs = {}
    chunks = {}
    source_pdfs = {}

    def block_network(*args, **kwargs):
        raise AssertionError("Real network requests are forbidden")

    monkeypatch.setattr(
        requests.sessions.Session, "request", block_network
    )

    session = Mock()

    for module in (documents, update):
        monkeypatch.setattr(
            module, "startSession", lambda *a, **k: session
        )

    monkeypatch.setattr(
        update, "createOpenAIClient", lambda *a, **k: Mock()
    )

    monkeypatch.setattr(
        refresh, "loadDocumentApiSettings",
        lambda: SimpleNamespace(
            docsUrl=url, gatewayKey="test-key"
        )
    )

    monkeypatch.setattr(
        refresh, "loadDatabaseApiSettings",
        lambda: SimpleNamespace(
            supabaseUrl=url, supabaseApiKey="test-key"
        )
    )

    def table(name):
        return {"documents": metadata, "chunks": chunks}[name]

    def upsert(session, url, name, row, conflictColumn):
        key = row[conflictColumn]
        target = table(name)
        target[key] = {**target.get(key, {}), **row}
        return [target[key]]

    def get_field(session, url, name, column, value, field):
        if value not in table(name):
            raise LookupError(value)
        return table(name)[value].get(field)

    def update_field(session, url, name, column, value,
                     field, field_value):
        table(name)[value][field] = field_value
        return [table(name)[value]]

    def read_rows(session, url, name, filters,
                  columns="*", limit=1000, offset=0, **kwargs):
        rows = list(table(name).values())

        if filters.get("status") == "eq.active":
            rows = [r for r in rows if r["status"] == "active"]

        return [dict(r) for r in rows[offset:offset + limit]]

    def delete_rows(session, url, name, column, value):
        target = table(name)
        for key in list(target):
            if target[key].get(column) == value:
                del target[key]

    def download_pdf(session, url, document_id):
        return pdfs[document_id]

    monkeypatch.setattr(
        documents, "listDocuments",
        lambda *a: {"documents": [dict(remote)]}
    )

    monkeypatch.setattr(
        documents, "downloadDocuments",
        lambda session, url, doc_id: source_pdfs[doc_id]
    )

    monkeypatch.setattr(documents, "getTableField", get_field)
    monkeypatch.setattr(documents, "insertTableRow", upsert)

    monkeypatch.setattr(
        documents, "pdfExists",
        lambda session, url, doc_id: doc_id in pdfs
    )

    monkeypatch.setattr(
        documents, "uploadPdf",
        lambda session, url, data, doc_id:
            pdfs.__setitem__(doc_id, data)
    )

    monkeypatch.setattr(
        documents, "deletePdf",
        lambda session, url, doc_id: pdfs.pop(doc_id, None)
    )

    monkeypatch.setattr(download, "searchTableRows", read_rows)
    monkeypatch.setattr(download, "downloadPdf", download_pdf)

    if hasattr(update, "downloadPdf"):
        monkeypatch.setattr(update, "downloadPdf", download_pdf)

    if hasattr(update, "updateTableField"):
        monkeypatch.setattr(
            update, "updateTableField", update_field
        )

    monkeypatch.setattr(store, "searchTableRows", read_rows)
    monkeypatch.setattr(store, "insertTableRow", upsert)
    monkeypatch.setattr(store, "deleteTableRow", delete_rows)

    def element(text, label="text", marker=None):
        row = {
            "text": text,
            "label": label,
            "page": 1,
            "pages": [1],
        }
        if marker is not None:
            row["marker"] = marker
        return row

    def parse_pdf(data):
        old = data == b"PDF version one"
        number = 1 if old else 2
        content = (
            "Old reporting rule."
            if old else "New reporting rule."
        )

        return [
            element(
                "COMMISSION DELEGATED REGULATION (EU) 2025/301",
                "section_header"
            ),
            element("of 23 October 2024", "section_header"),
            element("THE EUROPEAN COMMISSION,"),
            element("Whereas:"),
            element("It is necessary.", "list_item", "(1)"),
            element("HAS ADOPTED THIS REGULATION:"),
            element(f"Article {number}", "section_header"),
            element("Subject matter"),
            element(content),
        ]

    monkeypatch.setattr(parsing, "parse_pdf_bytes", parse_pdf)

    def embed(text):
        if "Old reporting rule" in text:
            return [1.0, 0.0, 0.0]
        if "New reporting rule" in text:
            return [0.0, 1.0, 0.0]
        return [0.0, 0.0, 1.0]

    monkeypatch.setattr(
        store, "createEmbeddings",
        lambda client, texts: [embed(text) for text in texts]
    )

    def fake_rpc(session, method, url, *, jsonData, timeout):
        assert method == "POST"
        assert url.endswith("/rest/v1/rpc/match_chunks")

        vector = jsonData["query_embedding"]
        results = []

        for chunk_id, row in chunks.items():
            score = sum(
                a * b for a, b in zip(
                    vector, row["embedding_vector"]
                )
            )
            if score >= jsonData["min_similarity"]:
                results.append({
                    "chunk_id": chunk_id,
                    "similarity": score,
                })

        results.sort(
            key=lambda row: row["similarity"], reverse=True
        )

        response = Mock()
        response.content = b"results"
        response.json.return_value = results[
            :jsonData["match_count"]
        ]
        return response

    monkeypatch.setattr(search, "sendApiRequest", fake_rpc)

    def publish(data):
        source_pdfs[doc_id] = data
        remote.update({
            "id": doc_id,
            "family_id": "32025R0301",
            "version_date": "2024-10-23",
            "language": "EN",
            "doc_type": "delegated_regulation",
            "title": "Delegated Regulation (EU) 2025/301",
            "status": "active",
            "sha256": hashlib.sha256(data).hexdigest(),
        })

    def retrieve(text):
        return search.searchSimilarChunks(
            session, url, embed(text)
        )

    # 1. New document.
    publish(b"PDF version one")
    refresh.refreshSearchData()

    assert metadata[doc_id]["status"] == "active"
    assert metadata[doc_id]["last_synced_at"]
    assert pdfs[doc_id] == b"PDF version one"

    old_hits = retrieve("Old reporting rule")
    assert old_hits
    assert all(
        chunks[key]["document_id"] == doc_id for key in old_hits
    )
    print("DEL-76: NEW DOCUMENT PASSED")

    # 2. Updated document.
    publish(b"PDF version two")
    refresh.refreshSearchData()

    assert pdfs[doc_id] == b"PDF version two"
    assert metadata[doc_id]["sha256"] == remote["sha256"]
    assert not retrieve("Old reporting rule")
    assert all(key not in chunks for key in old_hits)

    new_hits = retrieve("New reporting rule")
    assert new_hits
    assert all(
        chunks[key]["document_id"] == doc_id for key in new_hits
    )
    print("DEL-76: UPDATED DOCUMENT PASSED")

    # 3. Deleted document.
    remote["status"] = "deleted"
    refresh.refreshSearchData()

    assert metadata[doc_id]["status"] == "deleted"
    assert doc_id not in pdfs
    assert not chunks
    assert not retrieve("Old reporting rule")
    assert not retrieve("New reporting rule")
    print("DEL-76: DELETED DOCUMENT PASSED")
