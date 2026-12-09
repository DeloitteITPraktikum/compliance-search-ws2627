# Ingestion pipeline

The ingestion pipeline turns the regulation PDFs into searchable chunks with embeddings in Supabase. The query side (`compliance_search/query/`) searches those chunks.

```
download ──► parse ──► chunk ──► index
```

| Folder | Step |
|---|---|
| `downloading/` | Load the active documents and their PDFs from Supabase |
| `parsing/` | Read each PDF with pypdf, build lines, and label them with their section, article, recital or annex. `parsing/docling/` is a second parser that is run by hand so far (see below) |
| `chunking/` | Group the labelled lines into units (article, recital, annex) and cut them into chunks |
| `indexing/` | Embed the chunks and store them in the Supabase table `chunks` |
| `sync/` | The nightly job: sync the documents from the document API, then run the four steps in memory |
| `models/` | Data models of the pipeline: `Chunk`, `SectionLine` and the document types |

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

Both run the pipeline in memory and write no local files. Only the doc types `regulation` and `delegated_regulation` are parsed and chunked so far (`SUPPORTED_DOC_TYPES` in `downloading/download.py`).

## Run the steps one by one

To test a step and look at its output, run the steps by hand. Each step writes its result to `out/` and the next step reads it from there. Only the last step writes to the database.

| # | Step | Command | Reads | Writes |
|---|---|---|---|---|
| 1 | Download | `uv run --env-file setup/.env --project backend python -m compliance_search.ingestion.downloading.download` | Supabase | `out/pdfs/`, `out/metadata/` |
| 2 | Parse | `uv run --project backend python -m compliance_search.ingestion.parsing.main` | `out/pdfs/`, `out/metadata/` | `out/parsed/` |
| 3 | Chunk | `uv run --project backend python -m compliance_search.ingestion.chunking.main` | `out/parsed/`, `out/metadata/` | `out/chunks/` |
| 4 | Index | `uv run --env-file setup/.env --project backend python -m compliance_search.ingestion.indexing.store_chunks` | `out/chunks/` | **Supabase `chunks` (live)** |

A document that fails a step is reported and skipped, and its output from an earlier run is deleted, so the next step does not use stale files.

> [!NOTE]
> Step 2 currently fails for every PDF: `parsing/main.py` passes a file path to `parse_pdf`, which expects the PDF bytes. The nightly job is not affected, it passes the bytes. The two failing tests in `tests/test_parse_pdf.py` have the same cause.

**Trivial chunking, for comparison.** Cuts the text of every downloaded PDF (`out/metadata/` and `out/pdfs/`) into pieces of 2,000 characters with 200 characters overlap, without parsing. It writes `out/chunks/trivial/`, which step 4 does not read.

```bash
uv run --project backend python -m compliance_search.ingestion.chunking.trivial_chunking
```

## Parse with Docling (by hand)

`parsing/docling/` is a second parser next to the line-based one. Docling reads the layout, headings, lists and tables itself (no OCR, tables with TableFormer in accurate mode, cell text from the PDF text layer). Before Docling, sideways pages are turned upright; afterwards, headings that Docling took for a page header and letter-spaced headings are repaired. The settings are in `parsing/docling/docling_settings.py`, the steps in `parsing/docling/parser.py`.

It parses every PDF in `out/pdfs/` (any doc type) and writes one element file per document:

```bash
uv run --project backend python -m compliance_search.ingestion.parsing.docling.main
```

Each line of `out/parsed/docling/<doc_type>/<id>/elements.jsonl` is one element in reading order (label, text, page, bbox, …; tables also have their rows and columns). The fields are described in `parsing/docling/elements.py`.

> [!NOTE]
> The Docling parser is not part of the nightly refresh or of steps 2 to 4 yet: the chunker cannot read elements so far. On its first run Docling downloads its layout and table models.

## The `out/` folder

```
out/
├── pdfs/<doc_type>/<id>.pdf                       step 1
├── metadata/<id>.json                             step 1
├── parsed/<id>LinesParsed.jsonl                   step 2
│   └── docling/<doc_type>/<id>/elements.jsonl     Docling parser
└── chunks/<id>Chunks.jsonl                        step 3
    └── trivial/<id>TrivialChunks.jsonl            trivial chunking
```

`out/` is in `.gitignore`. Everything in it is generated and can be deleted at any time. The folders are set in `local_output.py`.
