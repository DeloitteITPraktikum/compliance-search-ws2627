"""Remove PDF watermarks before Docling reads the pages (step 1b of parser.py).

A watermark added with Adobe Acrobat ("Add Watermark") is a Form XObject that
every page draws on top of its text. Acrobat tags it in the form's
/PieceInfo: /ADBE_CompoundType /Private /Watermark. Docling reads the
diagonal letters of such a watermark as text and loses the layout of the page
(the VAIT, RS-10-2018-VA_DE: two section headers instead of eleven, pages
merged). pypdf finds the tagged forms and writes a copy of the PDF without
them: the form leaves the page's /XObject resources and its "Do" leaves the
page's content stream. Only the tag decides, never the text of the watermark,
so other documents and other watermark texts work the same way.
"""
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.generic import ContentStream, DictionaryObject, NameObject

# The tag Acrobat writes into /PieceInfo /ADBE_CompoundType of a watermark form
WATERMARK_TAG = "/Watermark"


def is_watermark(xobject) -> bool:
    """Is this XObject a form that Acrobat tagged as a watermark?"""
    xobject = xobject.get_object()
    if xobject.get("/Subtype") != "/Form":
        return False
    piece_info = xobject.get("/PieceInfo")
    compound = piece_info.get_object().get("/ADBE_CompoundType") if piece_info is not None else None
    return compound is not None and compound.get_object().get("/Private") == WATERMARK_TAG


def watermark_names(page) -> list[str]:
    """The names ("/Fm0") of the watermark forms in the XObject resources of a page."""
    resources = page.get("/Resources")
    xobjects = resources.get_object().get("/XObject") if resources is not None else None
    if xobjects is None:
        return []
    return [name for name, xobject in xobjects.get_object().items() if is_watermark(xobject)]


def find_watermarked_pages(reader: PdfReader) -> dict[int, list[str]]:
    """{page number: names of its watermark forms} for every page that has one."""
    pages = {}
    for page_number, page in enumerate(reader.pages, start=1):
        names = watermark_names(page)
        if names:
            pages[page_number] = names
    return pages


def strip_watermarks(page, names: list[str], writer: PdfWriter) -> None:
    """Remove the watermark forms `names` from one page of `writer`: the "Do" that draws them and the resource."""
    content = ContentStream(page.get_contents(), writer)
    content.operations = [(operands, operator) for operands, operator in content.operations
                          if not (operator == b"Do" and operands and operands[0] in names)]
    page.replace_contents(content)
    resources = page["/Resources"].get_object()
    xobjects = DictionaryObject(resources["/XObject"].get_object())  # a copy: resources may be shared by pages
    for name in names:
        xobjects.pop(NameObject(name), None)
    resources[NameObject("/XObject")] = xobjects


def watermark_free_copy(pdf_path: Path, watermarks: dict[int, list[str]], tmp_dir: Path) -> Path:
    """Write a copy of the PDF without the watermark forms; same file name, so the Docling document keeps it."""
    writer = PdfWriter(clone_from=pdf_path)
    for page_number, names in watermarks.items():
        strip_watermarks(writer.pages[page_number - 1], names, writer)
    out_dir = tmp_dir / "without_watermarks"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / pdf_path.name
    with out_path.open("wb") as file:
        writer.write(file)
    return out_path
