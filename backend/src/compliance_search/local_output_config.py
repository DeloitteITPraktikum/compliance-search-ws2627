"""Local folders for running the pipeline or the grader by hand.

The nightly sync keeps everything in memory and writes no files. When the steps
are run by hand (ingestion/downloading/download.py, ingestion/parsing/parse_documents.py,
ingestion/chunking/chunk_documents.py, ingestion/indexing/store_chunks.py), their files go to out/ in
the repository root. out/ is in .gitignore: everything in it is generated and
can be deleted at any time. The grader (evals/grade_authenticated.py) writes its
reports there too.
"""
from pathlib import Path

from compliance_search.backend_config import OUTPUT_DIRECTORY_NAME

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
LOCAL_OUTPUT = REPOSITORY_ROOT / OUTPUT_DIRECTORY_NAME

PDF_FOLDER = LOCAL_OUTPUT / "pdfs"  # <doc_type>/<id>.pdf, written by ingestion/downloading/download.py
METADATA_FOLDER = LOCAL_OUTPUT / "metadata"  # <id>.json, written by ingestion/downloading/download.py
PARSED_FOLDER = LOCAL_OUTPUT / "parsed"  # docling/<doc_type>/<id>/elements.jsonl, written by parsing/parse_documents.py
SOURCE_HASH_FILE = "source.sha256"  # beside elements.jsonl, identifies the PDF used for parsing
CHUNKS_FOLDER = LOCAL_OUTPUT / "chunks"  # <id>Chunks.jsonl, written by chunking/chunk_documents.py
GRADER_REPORTS_FOLDER = LOCAL_OUTPUT / "grader"  # <time>-<target>.json and .pdf, written by evals/grade_authenticated.py
