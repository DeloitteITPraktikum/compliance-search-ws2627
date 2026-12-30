# Ingestion pipeline

The nightly job starts in [refresh_search_data()](sync/refresh_search_data.py). It synchronizes document metadata and PDFs, then calls [update_chunks()](sync/update_chunks.py) to turn active PDFs into searchable passages in Supabase.

```
download ──► parse ──► chunk ──► index
```

| Entry point or folder | Step |
|---|---|
| [fetch_active_documents()](downloading/download.py) | Load active, supported documents and their PDFs from Supabase |
| [parse_documents()](parsing/parse_documents.py) | Parse each PDF with Docling into elements in reading order |
| [chunk_documents()](chunking/chunk_documents.py) | Split citable units such as articles and recitals into one or more chunks |
| [update_all_chunks()](indexing/store_chunks.py) | Embed new or changed chunks and remove obsolete rows from Supabase |
| `verification/` | Check the chunks and compare them with the PDF by eye. Not a pipeline step: nothing here changes the data |
| `sync/` | The nightly job: sync the documents from the document API, then run the four steps in memory |
| `models/` | Data models of the pipeline. `Chunk` is shared with the query side and lives in `compliance_search/models.py` |

For each step, the nightly job calls the first function in the module. The local command and its file helpers are grouped at the bottom.

## Before you start

- Run every command from the repository root.
- The shared defaults for services, parsing, chunking, storage, and retrieval are in [backend_config.py](../backend_config.py). The backend reads API credentials from `setup/.env`; change the defaults in this file for other settings.
- Put the keys in `setup/.env`:
  - `SUPABASE_API_KEY`: database and PDF storage
  - `GATEWAY_KEY`: document API and embeddings
  - The database endpoint is `DEFAULT_DATABASE_API_URL` in [backend_config.py](../backend_config.py).

## Refresh the search data

> [!WARNING]
> These commands write to the Supabase database the live app searches. Run them from `main`, not from an experimental branch.

**On GitHub (recommended):** Actions → *Refresh search data* → *Run workflow*. It also runs every night at 00:00 UTC (`.github/workflows/refresh_search_data.yml`).

**Locally, everything:** sync the documents from the document API, then rebuild the chunks.

```bash
uv run --env-file setup/.env --project backend python -m compliance_search.ingestion.sync.refresh_search_data
```

**Locally, only the chunks:** Check the active documents already in Supabase. The indexer skips unchanged documents with the expected chunk count. After changing parsing or chunking rules, bump `CHUNKER_VERSION` or pass `--force` for a one-off run. See [incremental synchronization](../../../../docs/reference/document-synchronization.md).

```bash
uv run --env-file setup/.env --project backend python -m compliance_search.ingestion.sync.update_chunks
```

Both run the pipeline in memory and write no local files. The doc types `regulation`, `delegated_regulation`, `implementing_regulation`, `consolidated`, `guideline` (EBA guidelines) and `circular` (BaFin circulars: MaRisk, BAIT, VAIT) are parsed and chunked ([SUPPORTED_DOC_TYPES](models/document_types.py)); the others are skipped.

### When a document fails

During the four chunk update steps, both refresh commands log the ID of each failed document and continue with the others. After indexing, any failed download, parse, chunking or indexing operation makes the command exit with an error and a count for each affected stage. Unsupported document types are skipped without counting as failures.

A PDF that fails before indexing keeps its stored chunks while the document remains active. A database write failure can leave partial changes. Errors affecting the whole run, such as a failure to load the document list, stop it immediately.

## Run the steps one by one

To test a step and look at its output, run the steps by hand. Each step writes its result to `out/` and the next step reads it from there. Only the last step writes to the database.

| # | Step | Command | Reads | Writes |
|---|---|---|---|---|
| 1 | Download | `uv run --env-file setup/.env --project backend python -m compliance_search.ingestion.downloading.download` | Supabase | `out/pdfs/`, `out/metadata/` |
| 2 | Parse | `uv run --project backend python -m compliance_search.ingestion.parsing.parse_documents` | `out/pdfs/` | `out/parsed/docling/` |
| 3 | Chunk | `uv run --project backend python -m compliance_search.ingestion.chunking.chunk_documents` | `out/parsed/docling/`, `out/metadata/` | `out/chunks/` |
| 4 | Index | `uv run --env-file setup/.env --project backend python -m compliance_search.ingestion.indexing.store_chunks` | `out/chunks/` | **Supabase `chunks` (live)** |

A document that fails a step is reported and skipped, and its output from an earlier run is deleted, so the next step does not use stale files.

Parsing with Docling is slow. After a chunker change, rerun only step 3.

The parser rejects incomplete Docling conversions and empty results. The nightly refresh counts these as parse failures, skips the affected documents and preserves their previously indexed chunks. The local parse command removes stale output for failed documents.

## View and verify the output

Run these after step 3, before you store anything.

**Check the chunks automatically.** Prints the units and the largest chunk per document, then every problem it finds: duplicate chunk IDs, labels the grader cannot read, leftover soft hyphens or amendment markers, empty texts. It exits with code 1 if there is a problem.

```bash
uv run --project backend python -m compliance_search.ingestion.verification.check_chunks
```

**Compare the chunks with the PDF, one document.** Writes `out/verify/<id>/compare.html`: the PDF pages on the left, their chunks on the right. A click on a chunk's page badge, or on the chunk in *Whole Document* mode, opens the page where it starts. Open it in the browser straight from disk. Without arguments it shows `32024R2956_EN`: the PDF from `docs/analysis/unlabled-pdfs/implementing_regulation/`, the chunks from `out/chunks/`.

```bash
uv run --project backend python -m compliance_search.ingestion.verification.verify_viewer --pdf out/pdfs/<doc_type>/<id>.pdf --chunks out/chunks/<id>Chunks.jsonl --out-dir out/verify/<id>
```

**Compare any active document, interactively.** Starts a local server at http://127.0.0.1:8765. Pick a document, and it is downloaded, parsed and chunked on the spot. Its *Pipeline* tab shows the trace: every Docling element with its section and its unit and chunks, or why it was dropped, and the decisions that fired on it, filterable by section, result and decision. It reads `setup/.env` itself and needs `SUPABASE_API_KEY` (or `GATEWAY_KEY` for the document API).

```bash
uv run --project backend python -m compliance_search.ingestion.verification.verify_server
```

The viewer checks the PDF's SHA-256 hash against the one saved with the parsed elements. A changed PDF or a missing hash triggers a fresh parse. This includes the first load of older output. If the document service supplies no hash, the viewer downloads the PDF again to check its content. **Re-run** always repeats parsing.

## How parsing and chunking work

**Parsing** (`parsing/parser.py` shows the steps in order). Docling reads the layout, headings, lists and tables itself (no OCR, tables with TableFormer in accurate mode, cell text from the PDF text layer). Before Docling runs, `prepare_pdf` checks for sideways pages and Acrobat watermarks. It makes one corrected copy only when needed. After conversion, the parser repairs headings that Docling took for page headers and restores word spacing in letter-spaced headings. The settings are in `parsing/docling_settings.py`. Each line of `out/parsed/docling/<doc_type>/<id>/elements.jsonl` is one element in reading order (label, text, page, bbox, …; tables include rows and column counts, with Markdown generated during chunking), described in `parsing/elements.py`. On its first run Docling downloads its layout and table models.

**Chunking**. In `chunking/chunker.py`, ingestion calls `chunk_elements` and the verification viewer calls `trace_elements`. Only the viewer collects a trace. Both use the same three steps in `run_chunking`.

1. Cut the document into level-1 sections: header, citations, recitals, enacting terms, final formula, annexes (`chunking/sections.py`). EBA guidelines have their own sections; only the four numbered guideline sections are chunked. BaFin circulars are told apart by their sections: a general and a special part (MaRisk) or numbered requirements (BAIT, VAIT).
2. Build the citable units (`chunking/units/`): a recital, an article, an annex, an annex column such as `Annex I – C_01.00`, or an EU template such as `Template EU OV1`. In EBA guidelines, every numbered paragraph is a unit (`Paragraph 75`, `chunking/units/paragraphs.py`), with its points, text after a page break and tables. In BaFin circulars, every module is a unit in MaRisk (`AT 4.3.4`, with the modules above it as headings) and every chapter in BAIT and VAIT (`Chapter 4`), `chunking/units/circulars.py`. Tables stay Markdown tables, and table rows split over a page break are merged.
3. Pack long units into chunks of at most 4,000 characters (`chunking/chunks.py`).

Every chunk carries a label the grader can read (`Article 5`, `Recital 12`, `Annex III`, `Paragraph 75`, `AT 4.3.4`, `Chapter 4`), its headings and its pages. `trace_elements` in `chunking/chunker.py` records for every element its section, units and chunks, or why it was dropped, and the decisions that fired on it (`chunking/decisions.py`).

## The `out/` folder

```
out/
├── pdfs/<doc_type>/<id>.pdf                       step 1
├── metadata/<id>.json                             step 1
├── parsed/docling/<doc_type>/<id>/                step 2
│   ├── elements.jsonl                             parsed elements
│   └── source.sha256                              PDF hash for the viewer
├── chunks/<id>Chunks.jsonl                        step 3
└── verify/<id>/                                   viewer and server
```

`out/` is in `.gitignore`. Everything in it is generated and can be deleted at any time. The folders are set in [local_output_config.py](../local_output_config.py).
