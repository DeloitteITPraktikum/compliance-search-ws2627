"""Turn sideways pages upright before Docling reads them (step 1 of parser.py).

Landscape tables printed on portrait pages would otherwise be read sideways.
pypdf finds those pages and writes a copy with /Rotate set on them.
"""

from collections import Counter
from pathlib import Path

from pypdf import PdfReader, PdfWriter

MIN_CHARS_FOR_ROTATION = 50  # ignore nearly empty pages in the rotation check


def find_sideways_pages(reader: PdfReader) -> dict[int, int]:
    """Return {page number: /Rotate to set} for pages printed sideways.

    Only pages without a /Rotate entry are checked. A page counts as
    sideways when most of its characters run up (needs 90) or down (270).
    """
    sideways = {}
    for page_number, page in enumerate(reader.pages, start=1):
        if (page.rotation or 0) % 360 != 0:
            continue

        chars = Counter()

        def visitor(text, cm, tm, font_dict, font_size):
            n = len(text.strip())
            if n:
                chars[text_direction(cm, tm)] += n

        page.extract_text(visitor_text=visitor)
        total = sum(chars.values())
        if total < MIN_CHARS_FOR_ROTATION:
            continue
        direction, count = chars.most_common(1)[0]
        if count / total > 0.5 and direction in ("up", "down"):
            sideways[page_number] = 90 if direction == "up" else 270
    return sideways


def derotated_copy(pdf_path: Path, rotations: dict[int, int], tmp_dir: Path) -> Path:
    """Write a copy of the PDF with /Rotate set on the given pages."""
    writer = PdfWriter(clone_from=pdf_path)
    for page_number, angle in rotations.items():
        writer.pages[page_number - 1].rotate(angle)
    out_path = tmp_dir / pdf_path.name  # same name, so the Docling document keeps it
    with out_path.open("wb") as f:
        writer.write(f)
    return out_path


def text_direction(cm: list[float], tm: list[float]) -> str:
    """Return the direction a text fragment runs on the page.

    "right" for normal text, "up" or "down" for text turned by 90° / 270°
    (landscape tables on a portrait page).
    """
    along_x = tm[0] * cm[0] + tm[1] * cm[2]
    along_y = tm[0] * cm[1] + tm[1] * cm[3]
    if along_y > abs(along_x):
        return "up"
    if -along_y > abs(along_x):
        return "down"
    return "right" if along_x >= 0 else "left"
