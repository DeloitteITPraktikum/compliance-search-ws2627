"""Document types supported by the ingestion pipeline."""

from typing import Literal, get_args

DocumentType = Literal[
    "regulation",
    "delegated_regulation",
    "implementing_regulation",
    "consolidated",
    "guideline",
    "circular",
]

SUPPORTED_DOC_TYPES: tuple[DocumentType, ...] = get_args(DocumentType)
