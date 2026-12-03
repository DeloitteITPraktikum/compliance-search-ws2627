"""Local folders for running the pipeline by hand.

The nightly sync keeps everything in memory and writes no files. When the steps
are run by hand (index/download_documents.py, processing/parsing/main.py,
processing/chunking/main.py, index/store_chunks.py), their files go to out/ in
the repository root. out/ is in .gitignore: everything in it is generated and
can be deleted at any time.
"""
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
LOCAL_OUTPUT = REPOSITORY_ROOT / "out"

PDF_FOLDER = LOCAL_OUTPUT / "pdfs"  # <doc_type>/<id>.pdf, written by download_documents.py
METADATA_FOLDER = LOCAL_OUTPUT / "metadata"  # <id>.json, written by download_documents.py
PARSED_FOLDER = LOCAL_OUTPUT / "parsed"  # <id>LinesParsed.jsonl, written by parsing/main.py
CHUNKS_FOLDER = LOCAL_OUTPUT / "chunks"  # <id>Chunks.jsonl, written by chunking/main.py
