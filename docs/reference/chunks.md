# Chunks

The output of the chunker and the input of embedding and storage. One chunk is one citable unit (one recital, article, annex unit, guideline paragraph, MaRisk module or BAIT/VAIT chapter) or, if the unit is longer than 4,000 characters, one part of it. Why: [decision 0010](../decisions/0010-chunk-delegated-regulations-by-article.md).

Documents of doc_type `regulation`, `delegated_regulation`, `implementing_regulation`, `consolidated`, `guideline` and `circular` are chunked. How the chunker works: [ingestion README](../../backend/src/compliance_search/ingestion/README.md#how-parsing-and-chunking-work).

Before building citation and embedding text, the chunker removes each soft hyphen (U+00AD) and any whitespace immediately after it. This rejoins words split across PDF lines, such as `Krypto\u00ad werte` → `Kryptowerte`. Ordinary hyphens in terms like `E-Geld-Token` stay intact.

The 4,000-character limit includes the context line and any repeated table header. If the header leaves no room for row text, chunking fails for that document. When a single paragraph or row needs several pieces, each piece can repeat up to 400 characters from the previous one, capped at half its length.

## Run it

From `backend/`, after downloading the PDFs:

```sh
uv run python -m compliance_search.ingestion.parsing.parse_documents
uv run python -m compliance_search.ingestion.chunking.chunk_documents
```

The nightly sync chunks in memory and writes no files. Run by hand, the parser writes `out/parsed/docling/<doc_type>/<document_id>/elements.jsonl` (Docling), and the chunker reads it together with `out/metadata/<document_id>.json` (if present), and writes `out/chunks/<document_id>Chunks.jsonl`, one chunk per line. `out/` is not in git.

## Fields

Defined in `backend/src/compliance_search/models.py`.

| Field | Example | Meaning |
|---|---|---|
| `chunk_id` | `32025R0301_EN#article#005#part-001` | `<document_id>#<unit key>#part-<n>`, unique |
| `document_id` | `32025R0301_EN` | `id` from the document API |
| `family_id` | `32025R0301` | From the document API. The grader matches on it |
| `version` | `2024-10-23` | `version_date` from the document API |
| `language` | `EN` | `DE` or `EN` |
| `doc_type` | `delegated_regulation` | From the document API |
| `unit_type` | `article` | `article`, `recital`, `annex`, `paragraph` (guidelines), `module` (MaRisk) or `chapter` (BAIT, VAIT) |
| `label` | `Article 5`, `Recital 12`, `Annex III`, `Annex I – C_01.00`, `Template EU OV1`, `Paragraph 75`, `AT 4.3.4`, `Chapter 4` | The citation label. `keys.normalize_article` reads it as `art:5`, `recital:12`, `annex:III`, `col:C_01.00`, `tpl:EU-OV1`, `para:75`, `AT 4.3.4`, `ch:4` |
| `chunk_part`, `chunk_count` | `1`, `2` | Part of the unit and number of parts, for units longer than 4,000 characters |
| `title` | `Time limits` | The article or annex title. `null` for recitals |
| `headings` | `["CHAPTER I GENERAL PROVISIONS"]` | Grouping headings above the article (title, chapter, section), outermost first. Empty for recitals |
| `page_start`, `page_end` | `2`, `3` | PDF pages the unit covers |
| `text` | `The initial notification shall …` | The unit's text without its number and title. Tables are Markdown tables. Use it for quotes |
| `embedding_text` | `<context line>\n<text>` | The input for the embedding. The context line is document title, headings and `<label> – <title>`, joined with ` \| ` |
| `chunker_version` | `5` | A change invalidates the document fingerprint and triggers fresh embeddings for older chunks. |
| `text_hash` | `3f1c…` | SHA-256 of `embedding_text`. Key for the embedding cache |

## What is not chunked

`header`, `citations`, `enacting_formula`, `final_formula` and footnotes, the notice and the list of amendments of consolidated texts, pictures, page headers and footers, and the introduction line before recital 1 (`Whereas:` / `in Erwägung nachstehender Gründe:`). In EBA guidelines, everything outside the four numbered guideline sections (for example the executive summary and consultation feedback of a Final Report). The pipeline trace (`trace_elements` in `chunking/chunker.py`) gives the reason for every dropped element.
