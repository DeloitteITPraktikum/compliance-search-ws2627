import pytest

from compliance_search.index import update_chunks


def useFakes(monkeypatch, downloadFailed=0, documentsFailed=0):
    steps = []
    monkeypatch.setattr(update_chunks, "startSession", lambda key, headers=None: "session")
    monkeypatch.setattr(update_chunks, "createOpenAIClient", lambda apiKey=None: "client")
    monkeypatch.setattr(
        update_chunks, "downloadDocuments",
        lambda session, url: steps.append("download") or {"failed": downloadFailed},
    )
    monkeypatch.setattr(update_chunks.parsing, "main", lambda: steps.append("parsing"))
    monkeypatch.setattr(update_chunks.chunking, "main", lambda: steps.append("chunking"))
    monkeypatch.setattr(update_chunks, "readChunks", lambda: steps.append("read") or [])
    monkeypatch.setattr(
        update_chunks, "updateAllChunks",
        lambda session, url, client, chunks: steps.append("store") or {"documents_failed": documentsFailed},
    )
    return steps


def test_the_four_steps_run_in_order(monkeypatch):
    steps = useFakes(monkeypatch)

    update_chunks.updateChunks("https://example.supabase.co", "key", "gateway")

    assert steps == ["download", "parsing", "chunking", "read", "store"]


def test_a_failed_document_makes_the_run_fail_so_the_team_is_notified(monkeypatch):
    useFakes(monkeypatch, documentsFailed=1)

    with pytest.raises(RuntimeError):
        update_chunks.updateChunks("https://example.supabase.co", "key", "gateway")
