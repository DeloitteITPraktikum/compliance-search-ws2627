"""Trivial chunking: split the text of each PDF into chunks of fixed size with overlap."""
import json
import re
from pypdf import PdfReader

from compliance_search.ingestion.local_output import CHUNKS_FOLDER, METADATA_FOLDER, PDF_FOLDER

# Folders with the PDFs and their metadata (both written by ingestion/downloading/download_documents.py)
PDF_DIR = PDF_FOLDER
METADATA_DIR = METADATA_FOLDER

# Where the chunks are written (out/ is not in git)
CHUNKS_DIR = CHUNKS_FOLDER / "trivial"

CHUNK_SIZE = 2000  # characters per chunk (about 500 tokens)
OVERLAP = 200 # characters of overlap between chunks (10 %)

def clean (text : str) -> str:
    """Replace line breaks and multiple spaces with a single space."""
    return re.sub(r"\s+", " ", text).strip()

def cut (text : str, size: int, overlap: int) -> list[str]:
    """Cut text into pieces of `size` characters; each piece shares `overlap` characters with the next."""    
    chunks = []
    start =0
    while start < len(text):
       chunks.append(text[start:start+size])
       if start + size >= len(text):
              break
       start = start + size -overlap 
    return chunks


def chunk_document(meta: dict) -> int:
    """Chunk one PDF and save its chunks as JSONL. Returns the number of chunks."""
    # Open the PDF that belongs to this metadata
    # The sync sorts the PDFs into pdfs/active/<doc_type>/
    reader = PdfReader(PDF_DIR / meta["doc_type"] / f"{meta['id']}.pdf")

    # All chunks of the document, filled in the loop below
    all_chunks = []
    for page_number, page in enumerate(reader.pages, start=1):
        text = clean(page.extract_text())
        pieces = cut(text, CHUNK_SIZE, OVERLAP)
        # Metadata needed for citations (document, version, page) and the grader (family_id).
        # Field names match ingestion/models/chunks.py.
        for number, piece in enumerate(pieces, start=1):
            all_chunks.append({
                "chunk_id": f"{meta['id']}#p{page_number}-{number}",
                "document_id": meta["id"],
                "family_id": meta["family_id"],
                "version": meta["version_date"],
                "language": meta["language"],
                "doc_type": meta["doc_type"],
                "page_start": page_number,
                "page_end": page_number,
                "text": piece,
            })
            

    # Save all chunks: one JSON object per line (JSONL)
    CHUNKS_DIR.mkdir(parents=True, exist_ok=True)
    chunks_file = CHUNKS_DIR / f"{meta['id']}TrivialChunks.jsonl"
    with chunks_file.open("w", encoding="utf-8") as file:
        for chunk in all_chunks:
            file.write(json.dumps(chunk, ensure_ascii=False) + "\n")

    print(f"{meta['id']}: {len(all_chunks)} chunks -> {chunks_file}")
    return len(all_chunks)

def main() -> None:
    """Chunk every document that has a PDF."""
    total = 0
    for metadata_file in sorted(METADATA_DIR.glob("*.json")):
        meta = json.loads(metadata_file.read_text(encoding="utf-8"))
        if not (PDF_DIR / meta["doc_type"] / f"{meta['id']}.pdf").exists():
            continue
        total = total + chunk_document(meta)

    print(f"done: {total} chunks")


# Only chunk when the file is run directly, not when it is imported
if __name__ == "__main__":
    main()