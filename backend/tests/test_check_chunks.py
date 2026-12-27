"""Detect duplicate identifiers and unreadable citation labels."""

from compliance_search.ingestion.verification.check_chunks import find_problems
from compliance_search.models import Chunk


def chunk(chunk_id, label="Article 5"):
    return Chunk(chunk_id=chunk_id, document_id="32025R0301_EN", family_id="32025R0301",
                 version="2024-10-23", language="EN", doc_type="delegated_regulation",
                 unit_type="article", label=label, title=None, headings=[], page_start=1, page_end=1,
                 text="Some text.", embedding_text=f"{label}\nSome text.", chunker_version="3", text_hash="x")


# Is a chunk_id that appears twice reported, because one row would overwrite the other in Supabase?
def test_repeated_chunk_id_is_reported():
    problems = find_problems([chunk("32025R0301_EN#article#5#part-1"), chunk("32025R0301_EN#article#5#part-1")])

    assert problems == ["32025R0301_EN#article#5#part-1: chunk_id appears twice"]


# Is a label the grader cannot turn into a key reported?
def test_label_without_grader_key_is_reported():
    problems = find_problems([chunk("32025R0301_EN#article#5#part-1", label="Preliminary remarks")])

    assert problems == ["32025R0301_EN#article#5#part-1: the grader cannot read the label 'Preliminary remarks'"]
