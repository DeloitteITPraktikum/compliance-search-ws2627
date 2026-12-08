# Ingestion pipeline

The ingestion pipeline turns the regulation PDFs into searchable chunks with embeddings in Supabase. The query side (`compliance_search/query/`) searches those chunks.

```
download ──► parse ──► chunk ──► index
```

| Folder | Step |
|---|---|
| `downloading/` | Load the active documents and their PDFs from Supabase |
| `parsing/` | Parse each PDF with Docling into elements in reading order |
| `chunking/` | Cut the elements into chunks (one per article, recital or annex unit) |
| `indexing/` | Embed the chunks and store them in the Supabase table `chunks` |
| `sync/` | The nightly job: sync the documents from the document API, then run the four steps in memory |
| `models/` | Data models of the pipeline. `Chunk` is shared with the query side and lives in `compliance_search/models.py` |

Each module's docstring has the details.

## Before you start

- Run every command from the repository root.
- Put the keys in `setup/.env`:
  - `SUPABASE_API_KEY`: database and PDF storage
  - `GATEWAY_KEY`: document API and embeddings
  - `SUPABASE_URL`: the project's database. Most steps fall back to the project's default URL; `sync/update_chunks.py` needs it set.

## Refresh the search data

> [!WARNING]
> These commands write to the Supabase database the live app searches. Run them from `main`, not from an experimental branch.

**On GitHub (recommended):** Actions → *Refresh search data* → *Run workflow*. It also runs every night at 00:00 UTC (`.github/workflows/refresh_search_data.yml`).

**Locally, everything:** sync the documents from the document API, then rebuild the chunks.

```bash
uv run --env-file setup/.env --project backend python -m compliance_search.ingestion.sync.refresh_search_data
```

**Locally, only the chunks:** for example after a change to the parser or chunker. The documents are not synced again.

```bash
uv run --env-file setup/.env --project backend python -m compliance_search.ingestion.sync.update_chunks
```

Both run the pipeline in memory and write no local files. The doc types `regulation`, `delegated_regulation`, `implementing_regulation` and `consolidated` are parsed and chunked (`SUPPORTED_DOC_TYPES` in `downloading/download.py`); the others are skipped.

## Run the steps one by one

To test a step and look at its output, run the steps by hand. Each step writes its result to `out/` and the next step reads it from there. Only the last step writes to the database.

| # | Step | Command | Reads | Writes |
|---|---|---|---|---|
| 1 | Download | `uv run --env-file setup/.env --project backend python -m compliance_search.ingestion.downloading.download` | Supabase | `out/pdfs/`, `out/metadata/` |
| 2 | Parse | `uv run --project backend python -m compliance_search.ingestion.parsing.main` | `out/pdfs/` | `out/parsed/docling/` |
| 3 | Chunk | `uv run --project backend python -m compliance_search.ingestion.chunking.main` | `out/parsed/docling/`, `out/metadata/` | `out/chunks/` |
| 4 | Index | `uv run --env-file setup/.env --project backend python -m compliance_search.ingestion.indexing.store_chunks` | `out/chunks/` | **Supabase `chunks` (live)** |

A document that fails a step is reported and skipped, and its output from an earlier run is deleted, so the next step does not use stale files.

Parsing with Docling is slow. After a chunker change, rerun only step 3.

## How parsing and chunking work

**Parsing** (`parsing/parser.py` shows the steps in order). Docling reads the layout, headings, lists and tables itself (no OCR, tables with TableFormer in accurate mode, cell text from the PDF text layer). Before Docling, sideways pages are turned upright; afterwards, headings that Docling took for a page header and letter-spaced headings are repaired. The settings are in `parsing/docling_settings.py`. Each line of `out/parsed/docling/<doc_type>/<id>/elements.jsonl` is one element in reading order (label, text, page, bbox, …; tables also have their rows and columns), described in `parsing/elements.py`. On its first run Docling downloads its layout and table models.

**Chunking** (`chunking/chunker.py` shows the steps in order):

1. Cut the document into level-1 sections: header, citations, recitals, enacting terms, final formula, annexes (`chunking/sections.py`).
2. Build the citable units (`chunking/units/`): a recital, an article, an annex, an annex column such as `Annex I – C_01.00`, or an EU template such as `Template EU OV1`. Tables stay Markdown tables, and table rows split over a page break are merged.
3. Pack long units into chunks of at most 4,000 characters (`chunking/chunks.py`).

Every chunk carries a label the grader can read (`Article 5`, `Recital 12`, `Annex III`), its headings and its pages. `trace_elements` in `chunking/chunker.py` records for every element its section, units and chunks, or why it was dropped, and the decisions that fired on it (`chunking/decisions.py`).

## The `out/` folder

```
out/
├── pdfs/<doc_type>/<id>.pdf                       step 1
├── metadata/<id>.json                             step 1
├── parsed/docling/<doc_type>/<id>/elements.jsonl  step 2
└── chunks/<id>Chunks.jsonl                        step 3
```

`out/` is in `.gitignore`. Everything in it is generated and can be deleted at any time. The folders are set in `local_output.py`.
