"""Turn Docling items into elements: plain dicts the chunker reads (step 3 of parser.py).

One element per Docling item, in reading order. Its fields:

    index         position in the document, from 0 (set by parser.py)
    label         Docling's kind of item: "section_header", "text", "list_item", "table", …
    page          first page of the item (or None)
    pages         every page the item lies on
    bbox          box of the item on its first page (PDF coordinates)
    text          the item's text ("" for tables)

Only on some elements:

    prov          every box, when the item is split over several boxes or pages
    marker        list items: the number or letter in front, e.g. "(1)", "(a)"
    enumerated    list items: whether the list is numbered
    level         section headers: Docling's heading level
    n_rows        tables: number of rows
    n_cols        tables: number of columns
    rows          tables: the cell texts, row by row
    markdown      tables: the table as Markdown
    rescued_from  headings that Docling took for a page header (see headings.py)
"""
from docling_core.types.doc import (
    ContentLayer,
    DoclingDocument,
    ListItem,
    SectionHeaderItem,
    TableItem,
)


def body_elements(doc: DoclingDocument) -> list[dict]:
    """Every body item of the document in reading order, as elements (without index)."""
    items = doc.iterate_items(included_content_layers={ContentLayer.BODY})
    return [item_element(doc, item) for item, _level in items]


def item_element(doc: DoclingDocument, item) -> dict:
    """One Docling item as a dict (without its index)."""
    provs = getattr(item, "prov", None) or []
    pages = sorted({p.page_no for p in provs})
    element = {
        "label": item.label.value,
        "page": pages[0] if pages else None,
        "pages": pages,
        "bbox": provs[0].bbox.model_dump(mode="json") if provs else None,
        "text": getattr(item, "text", ""),
    }
    if len(provs) > 1:
        # Item split over several boxes or pages: keep every box
        element["prov"] = [
            {
                "page": p.page_no,
                "bbox": p.bbox.model_dump(mode="json"),
                "charspan": list(p.charspan),
            }
            for p in provs
        ]
    if isinstance(item, ListItem):
        # Recital numbers and points like "(1)", "(a)"
        element["marker"] = item.marker
        element["enumerated"] = item.enumerated
    if isinstance(item, SectionHeaderItem):
        element["level"] = item.level
    if isinstance(item, TableItem):
        element["n_rows"] = item.data.num_rows
        element["n_cols"] = item.data.num_cols
        # A cell spanning several columns or rows appears in each of them
        element["rows"] = [[cell.text for cell in row] for row in item.data.grid]
        element["markdown"] = item.export_to_markdown(doc=doc)
        element["text"] = ""
    return element
