"""Documents on their way through the ingestion pipeline: downloaded, then parsed."""
from dataclasses import dataclass
from typing import Any


@dataclass
class DownloadedDocument:
    metadata: dict[str, Any]
    pdf_bytes: bytes

@dataclass
class DownloadReport:
    downloaded: list[str]
    failed: list[str]
    metadata: list[dict[str, Any]]
    pdf_bytes: bytes

@dataclass
class ParsedDocument:
    elements: list[dict[str, Any]]  # Docling elements in reading order (parsing/elements.py)
    metadata: dict[str, Any]
