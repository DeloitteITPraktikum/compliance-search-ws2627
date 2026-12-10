# 0013: Parse the regulatory PDFs with Docling

- Status: Proposed
- Date: 2026-12-08
- Owner: EliasGodschalk

## Context

The parser turns each PDF into text the chunker can cut into citable units. Until now it read the PDF line by line with pypdf and found the structure with our own rules: font sizes for headings and footnotes, patterns for articles, recitals and annexes, extra rules for rotated text and soft hyphens. That worked for delegated regulations, but every new doc type needed new rules, and some content it could not read at all:

- The annexes of the implementing regulations (`32024R2956`, `32024R3172`, `32025R0302`) are long tables with multi-line cells. Read line by line, the cells of one row get mixed up. A table experiment with pdfplumber (cell by cell) worked, but was too much custom code to keep.
- Many annex pages are landscape: 53 pages of `32024R3172` are turned sideways without a `/Rotate` entry.
- Consolidated texts, EBA guidelines and BaFin circulars have their own layouts (amendment markers, numbered paragraphs, modules), each with new heading and footnote rules.

What constrains the choice: zero cost, no external service for the document content, runs on a GitHub Actions runner without a GPU, and a licence we may use.

## Decision

We parse every PDF with Docling (MIT). It finds the layout (headings, text, list items, footnotes, page headers) with a layout model and reads tables with TableFormer, so the parser returns elements in reading order and tables with rows and columns. The settings are in `ingestion/parsing/docling_settings.py`: no OCR (the PDFs have an exact text layer), TableFormer in `accurate` mode, cell text taken from the PDF text layer.

Around Docling we keep three small steps of our own: turn sideways pages upright before Docling reads them, and afterwards repair two heading errors (headings Docling took for a page header, letter-spaced headings). The parser does not depend on the doc type; the doc-type rules live in the chunker.

## Alternatives

| Option | Why not |
|---|---|
| Keep the line-based pypdf parser | Cannot read the annex tables; every doc type needs its own font and pattern rules |
| pypdf parser plus pdfplumber for tables | Tried for the annex tables: works, but needs our own cell-by-cell table code next to the line rules |
| PyMuPDF (fitz) | AGPL licence; it extracts text and blocks, but the heading, footnote and table structure would still be our own rules |
| A hosted parsing API or a vision LLM | Costs money or needs an account, sends the documents to an external service, and results are not reproducible |
| OCR-based parsing | The PDFs are born-digital with an exact text layer; OCR is slower and adds recognition errors |

## Consequences

- Tables come out as tables: The chunker writes them as Markdown.
- One parser for all six doc types; new doc types need chunker rules, not parser rules.
- Parsing is much slower: on a laptop CPU 13 s for a 5-page delegated regulation and about 4 minutes for the 125 pages of `32024R3172_EN`. The nightly job parses every active PDF, so its timeout is 120 minutes and the Docling models are cached between runs. Watch the run time, especially for the CRR consolidated text (several hundred pages).
- Docling pulls in torch and model downloads (a much larger install than pypdf). The models are downloaded from Hugging Face on the first run.
- Docling's layout model makes its own mistakes, so we keep small repairs (headings) and per-doc-type handling in the chunker. A new Docling version can change the output: `uv.lock` pins the version, and an upgrade needs the chunk output checked again.
- Decision [0010](0010-chunk-delegated-regulations-by-article.md) describes chunking on the lines of the old parser. Its chunking rules (one article, one recital per chunk) still hold, but its details about lines and hyphens refer to the old parser.
