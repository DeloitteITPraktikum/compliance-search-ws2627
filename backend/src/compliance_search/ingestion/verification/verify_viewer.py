"""Build a side-by-side viewer to check chunks against the original PDF by eye.

Run it from the backend folder:

    .venv/bin/python -m compliance_search.ingestion.verification.verify_viewer

It writes to out/verify/<document_id>/:

    pages/page_01.png ...   every PDF page as an image (about 150 DPI), see page_filename
    compare.html            the viewer: all PDF pages, scrollable, on the left, their chunks on the right

Open compare.html straight from disk (file://), no server needed. To pick any
active document from the database and parse it on demand, run verify_server.py. The chunks,
their grader keys and the check_chunks problems are embedded in the page;
the page images are loaded by relative path. The page is for viewing only: it
has no review marks, notes or export.

The pages are rendered with pypdfium2. If the backend environment does not
have it, the script runs the rendering once through `uv run --with pypdfium2`.
"""
import argparse
import dataclasses
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

from compliance_search.ingestion.chunking.decisions import DECISIONS
from compliance_search.ingestion.local_output import CHUNKS_FOLDER, LOCAL_OUTPUT, REPOSITORY_ROOT
from compliance_search.ingestion.grader_keys import normalize_article
from compliance_search.ingestion.verification.check_chunks import find_problems, read_chunks
from compliance_search.models import Chunk

DEFAULT_PDF = REPOSITORY_ROOT / "docs/analysis/unlabled-pdfs/implementing_regulation/32024R2956_EN.pdf"
DEFAULT_CHUNKS = CHUNKS_FOLDER / "32024R2956_ENChunks.jsonl"
DEFAULT_OUT_DIR = LOCAL_OUTPUT / "verify" / "32024R2956_EN"

RENDER_SCALE = 2.0  # 72 DPI × 2 = 144 DPI, sharp enough to read footnotes
# A reporting template: "B_05.01", "C_01.00" (also inside a column code) or a Pillar 3 "EU OV1"
TEMPLATE_CODE = re.compile(r"\b[A-Z]_\d\d\.\d\d\b")
EU_TEMPLATE_CODE = re.compile(r"\bEU[ _-]?([A-Z][A-Za-z]{1,5}\d{1,2}[a-z]?|[A-Z]{3,4})\b")  # keys.TEMPLATE

# Name of one rendered page: page_01.png … page_99.png, then page_100.png … (at least two digits).
# render_pages (through RENDER_SCRIPT), the static viewer and verify_server all use this pattern.
PAGE_PATTERN = "page_{:02d}.png"


def page_filename(number: int) -> str:
    """File name of the rendered page with this 1-based number."""
    return PAGE_PATTERN.format(number)


# Rendering code, run either in this process or through uv when pypdfium2 is missing.
# It prints one JSON line: page count, how many pages were rendered and every page size in points.
RENDER_SCRIPT = """
import json
import sys
from pathlib import Path
import pypdfium2

pdf_path, pages_dir, scale, force, pattern = sys.argv[1], Path(sys.argv[2]), float(sys.argv[3]), sys.argv[4] == "1", sys.argv[5]
pages_dir.mkdir(parents=True, exist_ok=True)
pdf = pypdfium2.PdfDocument(pdf_path)
rendered = 0
sizes = []
for index in range(len(pdf)):
    page = pdf[index]
    sizes.append([round(value, 2) for value in page.get_size()])
    target = pages_dir / pattern.format(index + 1)
    if target.exists() and target.stat().st_size > 0 and not force:
        continue
    page.render(scale=scale).to_pil().save(target, optimize=True)
    rendered += 1
print(json.dumps({"page_count": len(pdf), "rendered": rendered, "sizes": sizes}))
"""


def render_pages_info(pdf_path: Path, pages_dir: Path, force: bool = False) -> dict:
    """Render every PDF page to pages_dir/page_XX.png.

    Returns page_count, rendered (pages drawn now, the rest were kept) and
    sizes (width and height of every page in PDF points).
    """
    arguments = [str(pdf_path), str(pages_dir), str(RENDER_SCALE), "1" if force else "0", PAGE_PATTERN]
    try:
        import pypdfium2  # noqa: F401
        command = [sys.executable, "-c", RENDER_SCRIPT, *arguments]
    except ImportError:
        if not shutil.which("uv"):
            raise RuntimeError("pypdfium2 is not installed and uv is not available to fetch it.")
        command = ["uv", "run", "--no-project", "--quiet", "--python", "3.12",
                   "--with", "pypdfium2", "--with", "pillow", "python", "-c", RENDER_SCRIPT, *arguments]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"rendering the pages failed: {result.stderr.strip()[-500:]}")
    return json.loads(result.stdout.strip().splitlines()[-1])


def render_pages(pdf_path: Path, pages_dir: Path, force: bool = False) -> int:
    """Render every PDF page to pages_dir/page_XX.png and return the page count."""
    info = render_pages_info(pdf_path, pages_dir, force)
    page_count, rendered = info["page_count"], info["rendered"]
    print(f"Pages: {page_count} in {pages_dir} ({rendered} rendered, {page_count - rendered} kept)")
    return page_count


def category(chunk: Chunk, grader_key: str | None) -> str:
    """The filter group of a chunk in the viewer."""
    if chunk.unit_type in ("recital", "article", "paragraph", "module", "chapter"):
        return chunk.unit_type
    if (grader_key or "").startswith("col:"):
        return "annex_column"
    if chunk.label.strip() == "Annex I" or chunk.label.startswith("Annex I "):
        return "annex_general"
    return "annex_other"


def template_code(chunk: Chunk) -> str | None:
    """The template a chunk belongs to (B_05.01, EU-OV1), from its label, headings or title."""
    for text in (chunk.label, *reversed(chunk.headings), chunk.title or ""):
        match = TEMPLATE_CODE.search(text)
        if match:
            return match[0]
        match = EU_TEMPLATE_CODE.search(text)
        if match:
            return f"EU-{match[1]}"
    return None


def build_viewer_data(chunks: list[Chunk], page_count: int, pdf_name: str,
                      page_urls: list[str] | None = None, page_sizes: list[list[float]] | None = None,
                      elements: list[dict] | None = None) -> dict:
    """Everything the viewer needs, as one JSON-ready dictionary.

    page_urls default to the relative ./pages/page_XX.png of the static compare.html;
    page_sizes (points per page) let the viewer reserve each page's height before it loads.
    elements are the rows of the pipeline trace (chunker.ElementTrace as dicts) for the
    Pipeline tab; only verify_server has them, the static compare.html shows the chunks only.
    With them come the explanations of the decisions they name (chunking/decisions.py).
    """
    problems = find_problems(chunks)
    problems_per_chunk: dict[str, list[str]] = {}
    for problem in problems:
        chunk_id, _, message = problem.partition(": ")
        problems_per_chunk.setdefault(chunk_id, []).append(message)

    rows = []
    for chunk in chunks:
        grader_key = normalize_article(chunk.family_id, chunk.label)
        rows.append({
            **chunk.model_dump(),
            "grader_key": grader_key,
            "problems": problems_per_chunk.get(chunk.chunk_id, []),
            "category": category(chunk, grader_key),
            "template": template_code(chunk),
            "chars": len(chunk.embedding_text),
        })

    first = chunks[0] if chunks else None
    # A unit is everything before "#part-" in the chunk_id: one recital, article, annex part or column
    units = {chunk.chunk_id.rsplit("#part-", 1)[0]: chunk.unit_type for chunk in chunks}
    return {
        "document_id": first.document_id if first else "",
        "family_id": first.family_id if first else "",
        "doc_type": first.doc_type if first else "",
        "version": first.version if first else "",
        "context": first.embedding_text.split("\n", 1)[0].split(" | ", 1)[0] if first else "",
        "pdf_name": pdf_name,
        "page_count": page_count,
        "page_urls": page_urls or [f"./pages/{page_filename(number)}" for number in range(1, page_count + 1)],
        "page_sizes": page_sizes or [],
        "chunk_count": len(chunks),
        "unit_count": len(units),
        "units_per_type": dict(Counter(units.values())),
        "max_chars": max((row["chars"] for row in rows), default=0),
        "char_limit": 4000,
        "problems": problems,
        "chunks": rows,
        "elements": elements or [],
        "decisions": {name: dataclasses.asdict(decision) for name, decision in DECISIONS.items()} if elements else {},
    }


build_viewer_payload = build_viewer_data  # the name verify_server uses


def render_html(data: dict | None, interactive: bool = False) -> str:
    """The viewer page with the data embedded; '</' is escaped so the JSON cannot end the script.

    With interactive=True (verify_server) the page starts without data and shows the document picker.
    """
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    title = f"PDF & Chunk Viewer · {data['document_id']}" if data else "PDF & Chunk Viewer"
    flag = "true" if interactive else "false"
    return (HTML_TEMPLATE.replace("__TITLE__", title).replace("__INTERACTIVE_FLAG__", flag)
            .replace("__DATA__", payload))


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a PDF-vs-chunks viewer for one document.")
    parser.add_argument("--pdf", type=Path, default=DEFAULT_PDF)
    parser.add_argument("--chunks", type=Path, default=DEFAULT_CHUNKS)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--force", action="store_true", help="render the page images again")
    arguments = parser.parse_args()

    chunks = read_chunks(arguments.chunks)
    pages = render_pages_info(arguments.pdf, arguments.out_dir / "pages", arguments.force)
    page_count = pages["page_count"]
    print(f"Pages: {page_count} in {arguments.out_dir / 'pages'} "
          f"({pages['rendered']} rendered, {page_count - pages['rendered']} kept)")
    data = build_viewer_data(chunks, page_count, arguments.pdf.name, page_sizes=pages["sizes"])

    out_file = arguments.out_dir / "compare.html"
    out_file.write_text(render_html(data), encoding="utf-8")
    print(f"Chunks: {data['chunk_count']} ({data['unit_count']} units), "
          f"{len(data['problems'])} problems, largest {data['max_chars']:,} characters")
    print(f"Open: {out_file.resolve().as_uri()}")


HTML_TEMPLATE = (Path(__file__).with_name("verify_viewer.html")).read_text(encoding="utf-8")


if __name__ == "__main__":
    main()
