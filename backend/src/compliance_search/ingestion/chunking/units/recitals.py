"""Step 2a: the recitals section -> one unit per recital ("Recital 12", key recital#012).

A recital starts at "(12)", either as the Docling list marker or at the start
of the text. Paragraphs without a number continue the recital before.
"""
from compliance_search.ingestion.chunking.decisions import note
from compliance_search.ingestion.chunking.text.cleaning import clean
from compliance_search.ingestion.chunking.text.patterns import RECITAL_START
from compliance_search.ingestion.chunking.units.draft import Block, DraftUnit, element_pages, element_positions


def recital_units(elements: list[dict]) -> list[DraftUnit]:
    """One unit per recital, from the elements of the recitals section."""
    units = []
    for element in elements:
        marker = (element.get("marker") or "").strip()
        number = RECITAL_START.match(marker + " ") if marker else None
        text = clean(element["text"])
        if not number:  # marker inside the text
            number = RECITAL_START.match(text)
            text = text[number.end():].strip() if number else text
        if number:
            recital = int(number.group(1))
            units.append(DraftUnit(f"recital#{recital:03d}", "recital", f"Recital {recital}", None, []))
        if units and text:
            units[-1].blocks.append(Block(text, element_pages(element), elements=element_positions(element)))
        elif text:
            note(element, "before_first_recital")
    return units
