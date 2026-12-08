"""Turn the units of one document into chunks: one chunk per article, recital or annex.

The context line in front of the embedding text names the document, the grouping
headings and the article, because embeddings do not read article numbers well
(handbook/08-pitfalls.md, item 1). Example:

    Delegated Regulation (EU) 2025/301: RTS on … | CHAPTER I … | Article 5 – Time limits
"""
import hashlib

from compliance_search.ingestion.chunking.group_units import Unit
from compliance_search.ingestion.chunking.split_units import split_unit
from compliance_search.models import Chunk

# Bump when the chunking rules change, so cached embeddings are rebuilt
CHUNKER_VERSION = "3"

LABEL_WORD = {"article": "Article", "recital": "Recital", "annex": "Annex"}


def build_chunks(units: list[Unit], metadata: dict) -> list[Chunk]:
    """Build one or more embedding-sized chunks per legal unit."""
    chunks = []
    for unit in units:
        label = f"{LABEL_WORD[unit.unit_type]} {unit.number}"
        heading = f"{label} – {unit.title}" if unit.title else label
        context_line = " | ".join([metadata["title"], *unit.headings, heading])
        parts = split_unit(unit, context_prefix=context_line)

        for part in parts:
            unit_number = part.number.zfill(3)
            embedding_text = f"{context_line}\n{part.text}"
            chunk_id = (
                f"{metadata['id']}#{part.unit_type}#{unit_number}"
                f"#part-{part.part:03d}"
            )

            chunks.append(Chunk(
                chunk_id=chunk_id,
                document_id=metadata["id"],
                family_id=metadata["family_id"],
                version=metadata["version_date"],
                language=metadata["language"],
                doc_type=metadata["doc_type"],
                unit_type=part.unit_type,
                label=label,
                chunk_part=part.part,
                chunk_count=part.part_count,
                title=part.title,
                headings=part.headings,
                page_start=min(part.pages),
                page_end=max(part.pages),
                text=part.text,
                embedding_text=embedding_text,
                chunker_version=CHUNKER_VERSION,
                text_hash=hashlib.sha256(embedding_text.encode("utf-8")).hexdigest(),
            ))
    return chunks
