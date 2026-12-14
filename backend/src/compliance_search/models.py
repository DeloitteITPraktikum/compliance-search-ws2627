"""Models shared by the ingestion pipeline and the query side.

- AskRequest, Citation, RetrievedPassage, AskResponse: request and response of
  POST /ask. Citations use the passage's inclusive PDF page range.
- Chunk: one citable unit as stored in the Supabase table ``chunks``. The
  ingestion pipeline writes it, the query side reads it.
"""
from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints, computed_field

# rules that question must be string, >1 char and removes whitespaces
# Question is a constrained field type based on the primitive str
Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class AskRequest(BaseModel):
    question: Question


class Citation(BaseModel):
    """One source the answer rests on."""

    document_id: str  # `id` from the document API
    version: str  # `version_date` from the document API
    article: str  # smallest named unit
    page_start: int
    page_end: int
    quote: str

    @computed_field
    @property
    def page(self) -> int:
        """Handbook PDF jump target. The passage can span more than one page."""
        return self.page_start


class RetrievedPassage(BaseModel):
    """One passage the search found."""

    document_id: str
    article: str  # smallest named unit


class AskResponse(BaseModel):
    answer: str
    citations: list[Citation]
    retrieved: list[RetrievedPassage] = []  # the top 10 passages, best first


# The kinds of citable units a document is cut into. Each article, recital,
# annex, guideline paragraph, MaRisk module or BAIT/VAIT chapter becomes one or
# more chunks (see ingestion/chunking/chunker.py).
UnitType = Literal["article", "recital", "annex", "paragraph", "module", "chapter"]


# A chunk holds one citable unit or one part of a longer unit.
class Chunk(BaseModel):

    chunk_id: str  # "<document_id>#<unit key>#part-<n>"

    # from the document API metadata
    document_id: str  # "32025R0301_EN"
    family_id: str  # "32025R0301", the grader matches on it
    version: str  # version_date, e.g. "2024-10-23"
    language: Literal["DE", "EN"]
    doc_type: str  # "delegated_regulation"

    unit_type: UnitType  # the same kinds of units as on the parsed lines
    label: str  # "Article 5" / "Recital 12" / "Annex III" / "Paragraph 75", readable by keys.normalize_article
    chunk_part: int = 1  # position of this chunk part within the original unit, starting at 1
    chunk_count: int = 1  # total number of chunk parts created from the original unit
    title: str | None  # article or annex title, None for recitals
    headings: list[str]  # grouping headings above the article, outermost first, e.g. ["TITLE II …", "CHAPTER I …"]

    page_start: int
    page_end: int

    text: str  # the unit's own text, without number and title, for quotes
    embedding_text: str  # context line + text, the input for the embedding

    chunker_version: str
    text_hash: str  # sha256 of embedding_text, key for the embedding cache
