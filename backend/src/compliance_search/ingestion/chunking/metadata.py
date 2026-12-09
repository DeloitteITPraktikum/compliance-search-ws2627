"""Document metadata read from the header of a document (EN or DE).

Used by main.py when the document API (out/metadata/<id>.json) leaves a field
out: the API metadata always wins. The fields: id, family_id, version_date,
language, doc_type and title ("Implementing Regulation (EU) 2024/2956").

    infer_metadata
    ├── infer_doc_type          if no doc type is given
    ├── consolidated_metadata   for consolidated texts, read from the id
    └── guideline_metadata      for EBA guidelines ("EBA/GL/2019/02" on page 1)
"""
import re

from compliance_search.ingestion.chunking.text.cleaning import clean
from compliance_search.ingestion.chunking.text.patterns import DEFAULT_DOC_TYPE, SECTION_RULES
from compliance_search.ingestion.models.document_types import DocumentType

MONTHS = {
    name: number
    for number, names in enumerate([
        ("january", "januar", "jänner"), ("february", "februar"), ("march", "märz"), ("april",),
        ("may", "mai"), ("june", "juni"), ("july", "juli"), ("august",), ("september",),
        ("october", "oktober"), ("november",), ("december", "dezember"),
    ], start=1)
    for name in names
}
REGULATION_NUMBER = re.compile(r"(REGULATION|VERORDNUNG) \(EU\) (?:No |Nr\. )?(\d{4}/\d+)", re.IGNORECASE)
ADOPTION_DATE = re.compile(r"^(?:of|vom) (\d{1,2})\.? (\w+) (\d{4})$", re.IGNORECASE)
TITLE_DATE = re.compile(r"\b(?:of|vom) (\d{1,2})\.? (\w+) (\d{4})$", re.IGNORECASE)

IMPLEMENTING_HEADER = re.compile(r"\bIMPLEMENTING REGULATION\b|DURCHFÜHRUNGSVERORDNUNG", re.IGNORECASE)
DELEGATED_HEADER = re.compile(r"\bDELEGATED REGULATION\b|\bDELEGIERTE VERORDNUNG\b", re.IGNORECASE)
REGULATION_TITLES = {
    "implementing_regulation": ("Implementing Regulation", "Durchführungsverordnung"),
    "delegated_regulation": ("Delegated Regulation", "Delegierte Verordnung"),
    "regulation": ("Regulation", "Verordnung"),
}

# Consolidated texts: the notice on page 1, the id 02024R1689-20240712_DE and the base act the notice names
CONSOLIDATED_NOTICE = re.compile(
    r"^(?:This text is meant purely as a documentation tool|Dieser Text dient lediglich zu Informationszwecken)"
)
CONSOLIDATED_ID = re.compile(r"^0(\d{4}[A-Z]\d{4})(?:-(\d{4})(\d{2})(\d{2}))?(?:_([A-Za-z]{2}))?$")
# EBA guidelines: the reference "EBA/GL/2019/02" on page 1, or an id like EBA-GL-2019-02_DE
GUIDELINE_REFERENCE = re.compile(r"\bEBA/GL/(\d{4})/(\d+)\b")
GUIDELINE_ID = re.compile(r"^EBA[-_]GL[-_](\d{4})[-_](\d+)(?:_([A-Za-z]{2}))?$", re.IGNORECASE)
# "25 February 2019" / "25. Februar 2019" on a line of its own
DATE_LINE = re.compile(r"^(\d{1,2})\.? (\w+) (\d{4})$")
# The name of the guidelines on page 1: "EBA Guidelines on outsourcing arrangements", "Leitlinien zu Auslagerungen"
GUIDELINE_TITLE = re.compile(r"\b(?:Guidelines|Leitlinien)\b")
ACT_NUMBER = re.compile(
    r"\b(REGULATION|VERORDNUNG|DIRECTIVE|RICHTLINIE)\s+((?:\((?:EU|EC|EG|EWG|EEC)\)\s+)?(?:(?:No|Nr\.)\s+)?"
    r"\d+/\d+(?:/(?:EU|EG|EC|EWG|EEC)\b)?)",
    re.IGNORECASE,
)


def infer_metadata(document_id: str, elements: list[dict], doc_type: DocumentType | None = None) -> dict:
    """Metadata from the document header (EN or DE); the document API overrides it.

    doc_type is read from the header unless it is given.
    """
    doc_type = doc_type or infer_doc_type(elements, document_id)
    if doc_type == "consolidated":
        return consolidated_metadata(document_id, elements)
    if doc_type == "guideline":
        return guideline_metadata(document_id, elements)
    texts = [clean(element["text"]) for element in elements[:20]]
    number = next((match.group(2) for text in texts if (match := REGULATION_NUMBER.search(text))), "")
    german = any(match.group(1).upper() == "VERORDNUNG" for text in texts if (match := REGULATION_NUMBER.search(text)))
    # "of 23 October 2024" on its own line, else at the end of the title line
    title_lines = [text for text in texts if REGULATION_NUMBER.search(text)][:1]
    candidates = [ADOPTION_DATE.match(text) for text in texts] + [TITLE_DATE.search(text) for text in title_lines]
    version_date = ""
    for match in candidates:
        if match and match.group(2).lower() in MONTHS:
            day, month, year = int(match.group(1)), MONTHS[match.group(2).lower()], int(match.group(3))
            version_date = f"{year:04d}-{month:02d}-{day:02d}"
            break
    family_id, _, language = document_id.rpartition("_")
    if not family_id or len(language) != 2:
        family_id, language = document_id, "DE" if german else "EN"
    english_kind, german_kind = REGULATION_TITLES[doc_type]
    kind = german_kind if german else english_kind
    return {
        "id": document_id,
        "family_id": family_id,
        "version_date": version_date,
        "language": language.upper(),
        "doc_type": doc_type,
        "title": f"{kind} (EU) {number}".strip() if number else kind,
    }


def infer_doc_type(elements: list[dict], document_id: str = "") -> DocumentType:
    """guideline, consolidated, implementing_regulation, delegated_regulation or regulation, read from the document header.

    An EBA guideline is known by its id (EBA-GL-2019-02_DE) or by the reference
    "EBA/GL/2019/02" on page 1.
    A consolidated text is known by its notice ("This text is meant purely as a
    documentation tool …") or by a CELEX id that starts with 0 (02024R1689-20240712_DE).

    "IMPLEMENTING REGULATION" / "DURCHFÜHRUNGSVERORDNUNG" and "DELEGATED
    REGULATION" / "DELEGIERTE VERORDNUNG" in the header decide first. Otherwise
    the citations do: the Parliament and Council adopt regulations, a plain
    Commission regulation follows the Commission rules of delegated regulations.
    """
    if GUIDELINE_ID.match(document_id) or any(
            GUIDELINE_REFERENCE.search(clean(element["text"])) for element in elements[:10]):
        return "guideline"
    if CONSOLIDATED_ID.match(document_id) or any(
            CONSOLIDATED_NOTICE.match(clean(element["text"])) for element in elements[:10]):
        return "consolidated"
    for element in elements[:30]:
        text = clean(element["text"])
        if IMPLEMENTING_HEADER.search(text):
            return "implementing_regulation"
        if DELEGATED_HEADER.search(text):
            return "delegated_regulation"
        if SECTION_RULES["regulation"].citations_start.match(text):
            return "regulation"
        if SECTION_RULES["delegated_regulation"].citations_start.match(text):
            return "delegated_regulation"
    return DEFAULT_DOC_TYPE


def consolidated_metadata(document_id: str, elements: list[dict]) -> dict:
    """Metadata of a consolidated text.

    The id 02024R1689-20240712_DE gives the family (the CELEX of the base act,
    32024R1689), the version date (2024-07-12) and the language. The title is
    the base act as the notice names it: "Regulation (EU) 2023/1114",
    "Regulation (EU) No 575/2013", "Directive 2013/36/EU", "Verordnung (EU) 2024/1689".
    """
    texts = [clean(element["text"]) for element in elements[:30]]
    act = next((match for text in texts if (match := ACT_NUMBER.search(text))), None)
    match = CONSOLIDATED_ID.match(document_id)
    if match:
        family_id = f"3{match[1]}"
        version_date = f"{match[2]}-{match[3]}-{match[4]}" if match[2] else ""
        language = (match[5] or "").upper()
    else:
        family_id, _, language = document_id.rpartition("_")
        family_id, version_date = family_id or document_id, ""
    if len(language) != 2:
        german = bool(act) and act[1].upper() in ("VERORDNUNG", "RICHTLINIE")
        language = "DE" if german else "EN"
    title = f"{act[1].capitalize()} {act[2]}" if act else ("Konsolidierte Fassung" if language == "DE" else "Consolidated text")
    return {
        "id": document_id,
        "family_id": family_id,
        "version_date": version_date,
        "language": language,
        "doc_type": "consolidated",
        "title": title,
    }


def guideline_metadata(document_id: str, elements: list[dict]) -> dict:
    """Metadata of an EBA guideline, from page 1 and the id.

    The reference "EBA/GL/2019/02" gives the family (EBA-GL-2019-02, like the
    id), the date line under it ("25 February 2019") the version date, and the
    first heading with "Guidelines" / "Leitlinien" the title, with the
    reference in brackets: "EBA Guidelines on outsourcing arrangements (EBA/GL/2019/02)".
    """
    first_page = [element for element in elements[:30] if element.get("page") in (None, 1)] or elements[:30]
    texts = [clean(element["text"]) for element in first_page]
    reference = next((match for text in texts if (match := GUIDELINE_REFERENCE.search(text))), None)
    id_match = GUIDELINE_ID.match(document_id)
    family_id, _, language = document_id.rpartition("_")
    if id_match:
        family_id = f"EBA-GL-{id_match[1]}-{id_match[2]}"
    elif reference:
        family_id = f"EBA-GL-{reference[1]}-{reference[2]}"
    elif not family_id:
        family_id = document_id
    names = [text for element, text in zip(first_page, texts)
             if element["label"] in ("section_header", "title") and GUIDELINE_TITLE.search(text)]
    if len(language) != 2:
        german = any(re.search(r"\bLeitlinien\b", text) for text in texts)
        language = "DE" if german else "EN"
    version_date = ""
    for text in texts:
        match = DATE_LINE.match(text)
        if match and match[2].lower() in MONTHS:
            version_date = f"{int(match[3]):04d}-{MONTHS[match[2].lower()]:02d}-{int(match[1]):02d}"
            break
    code = f"EBA/GL/{reference[1]}/{reference[2]}" if reference else family_id.replace("-", "/")
    name = names[0] if names else ("EBA-Leitlinien" if language.upper() == "DE" else "EBA Guidelines")
    return {
        "id": document_id,
        "family_id": family_id,
        "version_date": version_date,
        "language": language.upper(),
        "doc_type": "guideline",
        "title": f"{name} ({code})",
    }
