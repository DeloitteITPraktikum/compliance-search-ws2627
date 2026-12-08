"""Documents on their way through the ingestion pipeline: downloaded, then parsed."""
from dataclasses import dataclass
from typing import Any

from compliance_search.ingestion.models.sections import SectionLine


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
    lines: list[SectionLine]
    metadata: dict[str, Any]
