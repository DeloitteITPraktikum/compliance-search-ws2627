"""Turn sideways pages upright before Docling reads them (step 1 of parser.py).

Landscape tables printed on portrait pages would otherwise be read sideways.
pypdf finds those pages and writes a copy with /Rotate set on them.
"""

from collections import Counter

from pypdf import PdfReader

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
