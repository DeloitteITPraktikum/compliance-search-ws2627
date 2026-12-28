# Where to find things in Compliance Search

The API, ingestion stages, clients and development tools each keep their existing folders. Start with the task below, then use the package map to find the file that owns the behavior.

## Start with the task

- **An API response looks wrong.** Follow [POST /ask](../../backend/src/compliance_search/api/app.py) to [answer_pipeline.py](../../backend/src/compliance_search/query/answer/answer_pipeline.py). Check retrieved passages, then the model response and its citations.
- **A document is missing.** Start in [refresh_search_data.py](../../backend/src/compliance_search/ingestion/sync/refresh_search_data.py), then open [update_chunks.py](../../backend/src/compliance_search/ingestion/sync/update_chunks.py). The first function in each of the four stage modules is the nightly entry point. Local file commands are at the bottom.
- **An article is missing or mislabeled.** Start in [chunker.py](../../backend/src/compliance_search/ingestion/chunking/chunker.py) and follow `trace_elements()`. Compare the trace with the PDF using the [verification instructions](../../backend/src/compliance_search/ingestion/README.md).
- **A service call fails.** Start in [clients_config.py](../../backend/src/compliance_search/clients/clients_config.py), then open the client for the service involved.

## Running the renamed modules

From the backend directory, run the two local stages in order after downloading the PDFs. The parser writes the elements that the chunker reads. Both commands can remove stale local output. Neither command updates Supabase.

```sh
uv run python -m compliance_search.ingestion.parsing.parse_documents
uv run python -m compliance_search.ingestion.chunking.chunk_documents
```

The [terminal command](../../backend/src/compliance_search/query/answer/README.md) uses the same gateway and database credentials as the web API.

```sh
uv run --env-file ../setup/.env python -m compliance_search.query.answer.firstanswer
```

Use the same module paths in Python imports. Function names now use `snake_case`. Update Python imports and test mocks that reference the previous mixed-case names. The nightly workflow command, keyword arguments, file formats and output paths are unchanged.

### What stays together

- **Function names.** Use `snake_case` for Python functions, including private helpers. When renaming an existing function, update its callers, mocks and examples together.
- **Tools.** Keep verification beside ingestion. The viewer imports parsing and chunking helpers and loads its HTML template from the same directory. The prompt check belongs beside the prompt it exercises. A new tools directory would split those pairs.
- **Shared clients.** Keep the two general client modules in their current service folders. Their names already identify the protocol and many modules import them. Keep the ingestion models separate from the shared request/response and chunk models because their consumers differ.

## Coordination with active work

These integration notes cover the PR heads reviewed against cleanup commit `ad843c8`. The Git conflicts predate the module renames. No pull requests were modified.

| Pull request | Finding | Recommendation |
|---|---|---|
| [#68](https://github.com/DeloitteITPraktikum/compliance-search-ws2627/pull/68) · incremental synchronization | Git reports three conflicting files on the cleanup branch, [general_rest_api.py](../../backend/src/compliance_search/clients/rest/general_rest_api.py), [store_chunks.py](../../backend/src/compliance_search/ingestion/indexing/store_chunks.py) and [update_chunks.py](../../backend/src/compliance_search/ingestion/sync/update_chunks.py). The branch imports both current stage entry points and adds its own per-document loop. | Use the imports below when reconciling the two processing loops. Preserve skipping unchanged PDFs, the single embedding batch setting, stage-specific failure counts and recording a fingerprint only after successful storage. |
| [#69](https://github.com/DeloitteITPraktikum/compliance-search-ws2627/pull/69) · schema and document lifecycle | Git finds no text conflict. The lifecycle test uses the earlier parsing import and patches session and table helpers in their former modules. | A temporary copy of the test passed with the updated imports and mocks below. Apply these adjustments when integrating the lifecycle test. |
| [#66](https://github.com/DeloitteITPraktikum/compliance-search-ws2627/pull/66) · prompt builder | The old and new prompt paths already conflict against main, including [prompt_check.py](../../backend/src/compliance_search/query/answer/prompt_check.py) and [prompts.py](../../backend/src/compliance_search/query/answer/prompts.py). The cleanup branch also conflicts in [llm_api.py](../../backend/src/compliance_search/clients/openai/llm_api.py). The PR uses an older package path for `Chunk`. | Reconcile the prompt builder with the current query packages and [shared models](../../backend/src/compliance_search/models.py). The terminal demo has no dependency on the prompt builder. |

For the incremental refresh, import the single-document functions from the same modules as their multi-document counterparts.

```python
from compliance_search.ingestion.parsing.parse_documents import parse_document
from compliance_search.ingestion.chunking.chunk_documents import chunk_document
```

For the lifecycle test, update all function calls and mocks to `snake_case`. Import `parse_documents` as `parsing` from `compliance_search.ingestion.parsing`. Patch `documents.start_session` for the document service, `create_database_session` on both sync modules for Supabase, and `database_api.search_table_rows` once for both download and indexing.

## Package map

The first function in each ingestion stage is the entry point for the nightly job. The local command and file helpers appear at the end of each module.

### [api](../../backend/src/compliance_search/api)

| File | What it does |
|---|---|
| [app.py](../../backend/src/compliance_search/api/app.py) | Accepts POST /ask and sends validated questions to the answer pipeline. |
| [chat_routes.py](../../backend/src/compliance_search/api/chat_routes.py) | Lists, opens and deletes the saved chats of the logged-in user. |

### [compliance_search](../../backend/src/compliance_search)

| File | What it does |
|---|---|
| [models.py](../../backend/src/compliance_search/models.py) | Defines the request, response, citation and shared Chunk data models. |

### [chats](../../backend/src/compliance_search/chats)

| File | What it does |
|---|---|
| [chat_store.py](../../backend/src/compliance_search/chats/chat_store.py) | Reads and writes the saved chats in Supabase. |

### [query/answer](../../backend/src/compliance_search/query/answer)

| File | What it does |
|---|---|
| [answer_pipeline.py](../../backend/src/compliance_search/query/answer/answer_pipeline.py) | Embeds a question, retrieves evidence and validates the answer and citations. |
| [firstanswer.py](../../backend/src/compliance_search/query/answer/firstanswer.py) | Reads a question and prints the answer, sources and ranked results. |
| [prompt_check.py](../../backend/src/compliance_search/query/answer/prompt_check.py) | Manually checks prompt behavior with a sample passage and real model calls. |
| [README.md](../../backend/src/compliance_search/query/answer/README.md) | Explains the terminal command and question pipeline. |

### [query/question](../../backend/src/compliance_search/query/question)

| File | What it does |
|---|---|
| [question_retrieval.py](../../backend/src/compliance_search/query/question/question_retrieval.py) | Collects language and question text in the terminal. |

### [query/retrieval](../../backend/src/compliance_search/query/retrieval)

| File | What it does |
|---|---|
| [vector_search.py](../../backend/src/compliance_search/query/retrieval/vector_search.py) | Calls the Supabase search function and loads ranked passages. |
| [prompt_builder.py](../../backend/src/compliance_search/query/retrieval/prompt_builder.py) | Builds model instructions and numbered passages. |

### [ingestion](../../backend/src/compliance_search/ingestion)

| File | What it does |
|---|---|
| [README.md](../../backend/src/compliance_search/ingestion/README.md) | Explains the nightly job, manual commands, outputs and database writes. |
| [local_output.py](../../backend/src/compliance_search/ingestion/local_output.py) | Defines the output paths for local commands. |
| [run_report.py](../../backend/src/compliance_search/ingestion/run_report.py) | Counts refresh failures and formats progress for local runs. |
| [grader_keys.py](../../backend/src/compliance_search/ingestion/grader_keys.py) | Loads the student grader’s label normalization for verification. |

### [ingestion/sync](../../backend/src/compliance_search/ingestion/sync)

| File | What it does |
|---|---|
| [refresh_search_data.py](../../backend/src/compliance_search/ingestion/sync/refresh_search_data.py) | Nightly entry point. Synchronizes documents before rebuilding chunks. |
| [sync_documents.py](../../backend/src/compliance_search/ingestion/sync/sync_documents.py) | Compares document metadata and updates stored PDFs. |
| [update_chunks.py](../../backend/src/compliance_search/ingestion/sync/update_chunks.py) | Runs the four stages and reports failures after processing. |

### [ingestion/downloading](../../backend/src/compliance_search/ingestion/downloading)

| File | What it does |
|---|---|
| [download.py](../../backend/src/compliance_search/ingestion/downloading/download.py) | Fetches active PDFs in memory or saves local copies for inspection. |

### [ingestion/parsing](../../backend/src/compliance_search/ingestion/parsing)

| File | What it does |
|---|---|
| [parse_documents.py](../../backend/src/compliance_search/ingestion/parsing/parse_documents.py) | Runs parsing across documents and provides the local parse command. |
| [parser.py](../../backend/src/compliance_search/ingestion/parsing/parser.py) | Coordinates Docling and preprocessing for one PDF. |
| [derotate.py](../../backend/src/compliance_search/ingestion/parsing/derotate.py) | Turns sideways PDF pages upright. |
| [watermarks.py](../../backend/src/compliance_search/ingestion/parsing/watermarks.py) | Removes watermarks before parsing. |
| [docling_settings.py](../../backend/src/compliance_search/ingestion/parsing/docling_settings.py) | Configures Docling conversion. |
| [elements.py](../../backend/src/compliance_search/ingestion/parsing/elements.py) | Converts Docling output to the records the chunker expects. |
| [headings.py](../../backend/src/compliance_search/ingestion/parsing/headings.py) | Repairs incorrectly detected headings. |

### [ingestion/chunking](../../backend/src/compliance_search/ingestion/chunking)

| File | What it does |
|---|---|
| [chunk_documents.py](../../backend/src/compliance_search/ingestion/chunking/chunk_documents.py) | Runs chunking across documents and provides the local chunk command. |
| [chunker.py](../../backend/src/compliance_search/ingestion/chunking/chunker.py) | Chooses the rules for one document and traces where each element goes. |
| [metadata.py](../../backend/src/compliance_search/ingestion/chunking/metadata.py) | Infers missing metadata from document headers. |
| [sections.py](../../backend/src/compliance_search/ingestion/chunking/sections.py) | Labels and groups the major sections of a document. |
| [chunks.py](../../backend/src/compliance_search/ingestion/chunking/chunks.py) | Packs units into chunks, generates IDs and prepares text for embeddings. |
| [decisions.py](../../backend/src/compliance_search/ingestion/chunking/decisions.py) | Records which fallback rules and heuristics ran for each element. |

### [ingestion/chunking/text](../../backend/src/compliance_search/ingestion/chunking/text)

| File | What it does |
|---|---|
| [cleaning.py](../../backend/src/compliance_search/ingestion/chunking/text/cleaning.py) | Cleans text before the structure rules use it. |
| [patterns.py](../../backend/src/compliance_search/ingestion/chunking/text/patterns.py) | Holds shared text patterns and section rules. |

### [ingestion/chunking/units](../../backend/src/compliance_search/ingestion/chunking/units)

| File | What it does |
|---|---|
| [draft.py](../../backend/src/compliance_search/ingestion/chunking/units/draft.py) | Defines the temporary text blocks and units used before chunk creation. |
| [articles.py](../../backend/src/compliance_search/ingestion/chunking/units/articles.py) | Detects articles and their headings. |
| [recitals.py](../../backend/src/compliance_search/ingestion/chunking/units/recitals.py) | Identifies numbered recitals. |
| [annexes.py](../../backend/src/compliance_search/ingestion/chunking/units/annexes.py) | Finds annex units, templates and columns. |
| [tables.py](../../backend/src/compliance_search/ingestion/chunking/units/tables.py) | Turns tables into blocks for articles and annexes. |
| [paragraphs.py](../../backend/src/compliance_search/ingestion/chunking/units/paragraphs.py) | Identifies numbered EBA guideline paragraphs. |
| [circulars.py](../../backend/src/compliance_search/ingestion/chunking/units/circulars.py) | Identifies BaFin modules and chapters. |

### [ingestion/indexing](../../backend/src/compliance_search/ingestion/indexing)

| File | What it does |
|---|---|
| [store_chunks.py](../../backend/src/compliance_search/ingestion/indexing/store_chunks.py) | Embeds changed chunks, writes them and cleans up old rows. |

### [ingestion/models](../../backend/src/compliance_search/ingestion/models)

| File | What it does |
|---|---|
| [document_types.py](../../backend/src/compliance_search/ingestion/models/document_types.py) | Defines the supported document types. |
| [documents.py](../../backend/src/compliance_search/ingestion/models/documents.py) | Describes a downloaded PDF and its parsed representation. |

### [ingestion/verification](../../backend/src/compliance_search/ingestion/verification)

| File | What it does |
|---|---|
| [check_chunks.py](../../backend/src/compliance_search/ingestion/verification/check_chunks.py) | Checks generated chunk files for common problems. |
| [verify_server.py](../../backend/src/compliance_search/ingestion/verification/verify_server.py) | Serves the interactive viewer and computes traces on demand. |
| [verify_viewer.py](../../backend/src/compliance_search/ingestion/verification/verify_viewer.py) | Renders PDF pages and prepares data for the comparison view. |
| [verify_viewer.html](../../backend/src/compliance_search/ingestion/verification/verify_viewer.html) | Displays PDF pages, passages and trace information. |

### [clients](../../backend/src/compliance_search/clients)

| File | What it does |
|---|---|
| [clients_config.py](../../backend/src/compliance_search/clients/clients_config.py) | Reads environment settings for each external service. |

### [clients/rest](../../backend/src/compliance_search/clients/rest)

| File | What it does |
|---|---|
| [general_rest_api.py](../../backend/src/compliance_search/clients/rest/general_rest_api.py) | Creates HTTP sessions, rate limits requests and translates HTTP errors. |
| [database_api.py](../../backend/src/compliance_search/clients/rest/database_api.py) | Handles Supabase sessions, table operations and PDF storage. |
| [document_api.py](../../backend/src/compliance_search/clients/rest/document_api.py) | Lists source documents and downloads their files. |

### [clients/openai](../../backend/src/compliance_search/clients/openai)

| File | What it does |
|---|---|
| [general_openai_api.py](../../backend/src/compliance_search/clients/openai/general_openai_api.py) | Creates the model gateway client and translates SDK errors. |
| [embedding_api.py](../../backend/src/compliance_search/clients/openai/embedding_api.py) | Validates texts, batches embedding calls and checks vectors. |
| [llm_api.py](../../backend/src/compliance_search/clients/openai/llm_api.py) | Sends prompts and validates the model reply. |

## Rest of the repository

This inventory omits generated output, virtual environments, secrets and the map itself.

<details>
<summary>Root · 4 files</summary>

- [Root](../..) — [.gitattributes](../../.gitattributes), [.gitignore](../../.gitignore), [AGENTS.md](../../AGENTS.md), [README.md](../../README.md)

</details>

<details>
<summary>backend · 22 files</summary>

- [backend](../../backend) — [.dockerignore](../../backend/.dockerignore), [.python-version](../../backend/.python-version), [Dockerfile](../../backend/Dockerfile), [pyproject.toml](../../backend/pyproject.toml), [uv.lock](../../backend/uv.lock)
- [backend/tests/fixtures](../../backend/tests/fixtures) — [.gitkeep](../../backend/tests/fixtures/.gitkeep)
- [backend/tests](../../backend/tests) — [test_ask.py](../../backend/tests/test_ask.py), [test_check_chunks.py](../../backend/tests/test_check_chunks.py), [test_chunking_trace.py](../../backend/tests/test_chunking_trace.py), [test_circular_chunking.py](../../backend/tests/test_circular_chunking.py), [test_clients_config.py](../../backend/tests/test_clients_config.py), [test_headings.py](../../backend/tests/test_headings.py), [test_download.py](../../backend/tests/test_download.py), [test_general_openai_api.py](../../backend/tests/test_general_openai_api.py), [test_general_rest_api.py](../../backend/tests/test_general_rest_api.py), [test_guideline_chunking.py](../../backend/tests/test_guideline_chunking.py), [test_implementing_reg_chunking.py](../../backend/tests/test_implementing_reg_chunking.py), [test_pipeline_main.py](../../backend/tests/test_pipeline_main.py), [test_regulation_chunking.py](../../backend/tests/test_regulation_chunking.py), [test_store_chunks.py](../../backend/tests/test_store_chunks.py), [test_vector_search.py](../../backend/tests/test_vector_search.py), [test_verify_viewer.py](../../backend/tests/test_verify_viewer.py)

</details>

<details>
<summary>Package markers · 18 files</summary>

- [backend/src/compliance_search](../../backend/src/compliance_search) — [__init__.py](../../backend/src/compliance_search/__init__.py)
- [backend/src/compliance_search/api](../../backend/src/compliance_search/api) — [__init__.py](../../backend/src/compliance_search/api/__init__.py)
- [backend/src/compliance_search/clients](../../backend/src/compliance_search/clients) — [__init__.py](../../backend/src/compliance_search/clients/__init__.py)
- [backend/src/compliance_search/clients/openai](../../backend/src/compliance_search/clients/openai) — [__init__.py](../../backend/src/compliance_search/clients/openai/__init__.py)
- [backend/src/compliance_search/clients/rest](../../backend/src/compliance_search/clients/rest) — [__init__.py](../../backend/src/compliance_search/clients/rest/__init__.py)
- [backend/src/compliance_search/ingestion](../../backend/src/compliance_search/ingestion) — [__init__.py](../../backend/src/compliance_search/ingestion/__init__.py)
- [backend/src/compliance_search/ingestion/chunking](../../backend/src/compliance_search/ingestion/chunking) — [__init__.py](../../backend/src/compliance_search/ingestion/chunking/__init__.py)
- [backend/src/compliance_search/ingestion/chunking/text](../../backend/src/compliance_search/ingestion/chunking/text) — [__init__.py](../../backend/src/compliance_search/ingestion/chunking/text/__init__.py)
- [backend/src/compliance_search/ingestion/chunking/units](../../backend/src/compliance_search/ingestion/chunking/units) — [__init__.py](../../backend/src/compliance_search/ingestion/chunking/units/__init__.py)
- [backend/src/compliance_search/ingestion/downloading](../../backend/src/compliance_search/ingestion/downloading) — [__init__.py](../../backend/src/compliance_search/ingestion/downloading/__init__.py)
- [backend/src/compliance_search/ingestion/indexing](../../backend/src/compliance_search/ingestion/indexing) — [__init__.py](../../backend/src/compliance_search/ingestion/indexing/__init__.py)
- [backend/src/compliance_search/ingestion/models](../../backend/src/compliance_search/ingestion/models) — [__init__.py](../../backend/src/compliance_search/ingestion/models/__init__.py)
- [backend/src/compliance_search/ingestion/parsing](../../backend/src/compliance_search/ingestion/parsing) — [__init__.py](../../backend/src/compliance_search/ingestion/parsing/__init__.py)
- [backend/src/compliance_search/ingestion/sync](../../backend/src/compliance_search/ingestion/sync) — [__init__.py](../../backend/src/compliance_search/ingestion/sync/__init__.py)
- [backend/src/compliance_search/ingestion/verification](../../backend/src/compliance_search/ingestion/verification) — [__init__.py](../../backend/src/compliance_search/ingestion/verification/__init__.py)
- [backend/src/compliance_search/query](../../backend/src/compliance_search/query) — [__init__.py](../../backend/src/compliance_search/query/__init__.py)
- [backend/src/compliance_search/query/answer](../../backend/src/compliance_search/query/answer) — [__init__.py](../../backend/src/compliance_search/query/answer/__init__.py)
- [backend/src/compliance_search/query/retrieval](../../backend/src/compliance_search/query/retrieval) — [__init__.py](../../backend/src/compliance_search/query/retrieval/__init__.py)

</details>

<details>
<summary>frontend · 1 files</summary>

- [frontend/app](../../frontend/app) — [page.tsx](../../frontend/app/page.tsx)

</details>

<details>
<summary>db · 4 files</summary>

- [db/migrations](../../db/migrations) — [.gitkeep](../../db/migrations/.gitkeep), [20261203000000_create_documents.sql](../../db/migrations/20261203000000_create_documents.sql), [20261203000100_create_chunks.sql](../../db/migrations/20261203000100_create_chunks.sql), [20261203000200_match_chunks.sql](../../db/migrations/20261203000200_match_chunks.sql)

</details>

<details>
<summary>setup · 11 files</summary>

- [setup](../../setup) — [.env.example](../../setup/.env.example), [.python-version](../../setup/.python-version), [README.md](../../setup/README.md), [chat.py](../../setup/chat.py), [check.py](../../setup/check.py), [download_all_pdfs.py](../../setup/download_all_pdfs.py), [download_pdf.py](../../setup/download_pdf.py), [embed.py](../../setup/embed.py), [list_documents.py](../../setup/list_documents.py), [pyproject.toml](../../setup/pyproject.toml), [uv.lock](../../setup/uv.lock)

</details>

<details>
<summary>evals · 7 files</summary>

- [evals/gold](../../evals/gold) — [.gitkeep](../../evals/gold/.gitkeep)
- [evals/history](../../evals/history) — [.gitkeep](../../evals/history/.gitkeep)
- [evals/student_kit](../../evals/student_kit) — [README.md](../../evals/student_kit/README.md), [grade.py](../../evals/student_kit/grade.py), [keys.py](../../evals/student_kit/keys.py), [metrics.py](../../evals/student_kit/metrics.py), [sample.jsonl](../../evals/student_kit/sample.jsonl)

</details>

<details>
<summary>openapi · 2 files</summary>

- [openapi](../../openapi) — [document-api.json](../../openapi/document-api.json), [model-gateway.json](../../openapi/model-gateway.json)

</details>

<details>
<summary>handbook · 11 files</summary>

- [handbook](../../handbook) — [01-task.md](../../handbook/01-task.md), [02-quickstart.md](../../handbook/02-quickstart.md), [03-document-api.md](../../handbook/03-document-api.md), [04-models.md](../../handbook/04-models.md), [05-corpus.md](../../handbook/05-corpus.md), [06-scoring.md](../../handbook/06-scoring.md), [07-stack.md](../../handbook/07-stack.md), [08-pitfalls.md](../../handbook/08-pitfalls.md), [09-faq.md](../../handbook/09-faq.md), [10-docs.md](../../handbook/10-docs.md), [README.md](../../handbook/README.md)

</details>

<details>
<summary>docs · 104 files</summary>

- [docs/analysis](../analysis) — [README.md](../analysis/README.md)
- [docs/analysis/doc-type-structure](../analysis/doc-type-structure) — [README.md](../analysis/doc-type-structure/README.md), [circular.md](../analysis/doc-type-structure/circular.md), [consolidated.md](../analysis/doc-type-structure/consolidated.md), [delegated_regulation.md](../analysis/doc-type-structure/delegated_regulation.md), [doc_type_analysis.md](../analysis/doc-type-structure/doc_type_analysis.md), [guideline.md](../analysis/doc-type-structure/guideline.md), [implementing_regulation.md](../analysis/doc-type-structure/implementing_regulation.md), [regulation.md](../analysis/doc-type-structure/regulation.md)
- [docs/analysis/images](../analysis/images) — [labeled-pdf-sections-tab.png](../analysis/images/labeled-pdf-sections-tab.png)
- [docs/analysis/labeled-pdfs/circular/BAIT-VAIT](../analysis/labeled-pdfs/circular/BAIT-VAIT) — [RS-10-2017-BA_DE.pdf](../analysis/labeled-pdfs/circular/BAIT-VAIT/RS-10-2017-BA_DE.pdf), [RS-10-2017-BA_EN.pdf](../analysis/labeled-pdfs/circular/BAIT-VAIT/RS-10-2017-BA_EN.pdf), [RS-10-2018-VA_DE.pdf](../analysis/labeled-pdfs/circular/BAIT-VAIT/RS-10-2018-VA_DE.pdf)
- [docs/analysis/labeled-pdfs/circular/MaRisk](../analysis/labeled-pdfs/circular/MaRisk) — [RS-05-2023-BA_EN.pdf](../analysis/labeled-pdfs/circular/MaRisk/RS-05-2023-BA_EN.pdf), [RS-06-2024-BA_DE.pdf](../analysis/labeled-pdfs/circular/MaRisk/RS-06-2024-BA_DE.pdf)
- [docs/analysis/labeled-pdfs/consolidated](../analysis/labeled-pdfs/consolidated) — [02013L0036-20260111_EN.pdf](../analysis/labeled-pdfs/consolidated/02013L0036-20260111_EN.pdf), [02013R0575-20260101_DE.pdf](../analysis/labeled-pdfs/consolidated/02013R0575-20260101_DE.pdf), [02013R0575-20260101_EN.pdf](../analysis/labeled-pdfs/consolidated/02013R0575-20260101_EN.pdf), [02023R1114-20240109_DE.pdf](../analysis/labeled-pdfs/consolidated/02023R1114-20240109_DE.pdf), [02023R1114-20240109_EN.pdf](../analysis/labeled-pdfs/consolidated/02023R1114-20240109_EN.pdf), [02024R1689-20240712_DE.pdf](../analysis/labeled-pdfs/consolidated/02024R1689-20240712_DE.pdf)
- [docs/analysis/labeled-pdfs/delegated_regulation](../analysis/labeled-pdfs/delegated_regulation) — [32016R0098_EN.pdf](../analysis/labeled-pdfs/delegated_regulation/32016R0098_EN.pdf), [32024R1772_DE.pdf](../analysis/labeled-pdfs/delegated_regulation/32024R1772_DE.pdf), [32024R1772_EN.pdf](../analysis/labeled-pdfs/delegated_regulation/32024R1772_EN.pdf), [32024R1773_DE.pdf](../analysis/labeled-pdfs/delegated_regulation/32024R1773_DE.pdf), [32024R1773_EN.pdf](../analysis/labeled-pdfs/delegated_regulation/32024R1773_EN.pdf), [32024R1774_DE.pdf](../analysis/labeled-pdfs/delegated_regulation/32024R1774_DE.pdf), [32024R1774_EN.pdf](../analysis/labeled-pdfs/delegated_regulation/32024R1774_EN.pdf), [32025R0301_DE.pdf](../analysis/labeled-pdfs/delegated_regulation/32025R0301_DE.pdf), [32025R0301_EN.pdf](../analysis/labeled-pdfs/delegated_regulation/32025R0301_EN.pdf), [32025R0420_DE.pdf](../analysis/labeled-pdfs/delegated_regulation/32025R0420_DE.pdf), [32025R0420_EN.pdf](../analysis/labeled-pdfs/delegated_regulation/32025R0420_EN.pdf), [32025R0532_DE.pdf](../analysis/labeled-pdfs/delegated_regulation/32025R0532_DE.pdf), [32025R0532_EN.pdf](../analysis/labeled-pdfs/delegated_regulation/32025R0532_EN.pdf)
- [docs/analysis/labeled-pdfs/guideline](../analysis/labeled-pdfs/guideline) — [EBA-GL-2019-02_DE.pdf](../analysis/labeled-pdfs/guideline/EBA-GL-2019-02_DE.pdf), [EBA-GL-2019-02_EN.pdf](../analysis/labeled-pdfs/guideline/EBA-GL-2019-02_EN.pdf)
- [docs/analysis/labeled-pdfs/implementing_regulation](../analysis/labeled-pdfs/implementing_regulation) — [32024R2956_EN.pdf](../analysis/labeled-pdfs/implementing_regulation/32024R2956_EN.pdf), [32024R3172_DE.pdf](../analysis/labeled-pdfs/implementing_regulation/32024R3172_DE.pdf), [32024R3172_EN.pdf](../analysis/labeled-pdfs/implementing_regulation/32024R3172_EN.pdf), [32025R0302_DE.pdf](../analysis/labeled-pdfs/implementing_regulation/32025R0302_DE.pdf), [32025R0302_EN.pdf](../analysis/labeled-pdfs/implementing_regulation/32025R0302_EN.pdf)
- [docs/analysis/labeled-pdfs/regulation](../analysis/labeled-pdfs/regulation) — [32022R2554_DE.pdf](../analysis/labeled-pdfs/regulation/32022R2554_DE.pdf), [32022R2554_EN.pdf](../analysis/labeled-pdfs/regulation/32022R2554_EN.pdf), [32024R1689_EN.pdf](../analysis/labeled-pdfs/regulation/32024R1689_EN.pdf)
- [docs/analysis/unlabled-pdfs/circular](../analysis/unlabled-pdfs/circular) — [RS-05-2023-BA_EN.pdf](../analysis/unlabled-pdfs/circular/RS-05-2023-BA_EN.pdf), [RS-06-2024-BA_DE.pdf](../analysis/unlabled-pdfs/circular/RS-06-2024-BA_DE.pdf), [RS-10-2017-BA_DE.pdf](../analysis/unlabled-pdfs/circular/RS-10-2017-BA_DE.pdf), [RS-10-2017-BA_EN.pdf](../analysis/unlabled-pdfs/circular/RS-10-2017-BA_EN.pdf), [RS-10-2018-VA_DE.pdf](../analysis/unlabled-pdfs/circular/RS-10-2018-VA_DE.pdf)
- [docs/analysis/unlabled-pdfs/consolidated](../analysis/unlabled-pdfs/consolidated) — [02013L0036-20260111_EN.pdf](../analysis/unlabled-pdfs/consolidated/02013L0036-20260111_EN.pdf), [02013R0575-20260101_DE.pdf](../analysis/unlabled-pdfs/consolidated/02013R0575-20260101_DE.pdf), [02013R0575-20260101_EN.pdf](../analysis/unlabled-pdfs/consolidated/02013R0575-20260101_EN.pdf), [02023R1114-20240109_DE.pdf](../analysis/unlabled-pdfs/consolidated/02023R1114-20240109_DE.pdf), [02023R1114-20240109_EN.pdf](../analysis/unlabled-pdfs/consolidated/02023R1114-20240109_EN.pdf), [02024R1689-20240712_DE.pdf](../analysis/unlabled-pdfs/consolidated/02024R1689-20240712_DE.pdf)
- [docs/analysis/unlabled-pdfs/delegated_regulation](../analysis/unlabled-pdfs/delegated_regulation) — [32016R0098_EN.pdf](../analysis/unlabled-pdfs/delegated_regulation/32016R0098_EN.pdf), [32024R1772_DE.pdf](../analysis/unlabled-pdfs/delegated_regulation/32024R1772_DE.pdf), [32024R1772_EN.pdf](../analysis/unlabled-pdfs/delegated_regulation/32024R1772_EN.pdf), [32024R1773_DE.pdf](../analysis/unlabled-pdfs/delegated_regulation/32024R1773_DE.pdf), [32024R1773_EN.pdf](../analysis/unlabled-pdfs/delegated_regulation/32024R1773_EN.pdf), [32024R1774_DE.pdf](../analysis/unlabled-pdfs/delegated_regulation/32024R1774_DE.pdf), [32024R1774_EN.pdf](../analysis/unlabled-pdfs/delegated_regulation/32024R1774_EN.pdf), [32025R0301_DE.pdf](../analysis/unlabled-pdfs/delegated_regulation/32025R0301_DE.pdf), [32025R0301_EN.pdf](../analysis/unlabled-pdfs/delegated_regulation/32025R0301_EN.pdf), [32025R0420_DE.pdf](../analysis/unlabled-pdfs/delegated_regulation/32025R0420_DE.pdf), [32025R0420_EN.pdf](../analysis/unlabled-pdfs/delegated_regulation/32025R0420_EN.pdf), [32025R0532_DE.pdf](../analysis/unlabled-pdfs/delegated_regulation/32025R0532_DE.pdf), [32025R0532_EN.pdf](../analysis/unlabled-pdfs/delegated_regulation/32025R0532_EN.pdf)
- [docs/analysis/unlabled-pdfs/guideline](../analysis/unlabled-pdfs/guideline) — [EBA-GL-2019-02_DE.pdf](../analysis/unlabled-pdfs/guideline/EBA-GL-2019-02_DE.pdf), [EBA-GL-2019-02_EN.pdf](../analysis/unlabled-pdfs/guideline/EBA-GL-2019-02_EN.pdf)
- [docs/analysis/unlabled-pdfs/implementing_regulation](../analysis/unlabled-pdfs/implementing_regulation) — [32024R2956_EN.pdf](../analysis/unlabled-pdfs/implementing_regulation/32024R2956_EN.pdf), [32024R3172_DE.pdf](../analysis/unlabled-pdfs/implementing_regulation/32024R3172_DE.pdf), [32024R3172_EN.pdf](../analysis/unlabled-pdfs/implementing_regulation/32024R3172_EN.pdf), [32025R0302_DE.pdf](../analysis/unlabled-pdfs/implementing_regulation/32025R0302_DE.pdf), [32025R0302_EN.pdf](../analysis/unlabled-pdfs/implementing_regulation/32025R0302_EN.pdf)
- [docs/analysis/unlabled-pdfs/regulation](../analysis/unlabled-pdfs/regulation) — [32022R2554_DE.pdf](../analysis/unlabled-pdfs/regulation/32022R2554_DE.pdf), [32022R2554_EN.pdf](../analysis/unlabled-pdfs/regulation/32022R2554_EN.pdf), [32024R1689_EN.pdf](../analysis/unlabled-pdfs/regulation/32024R1689_EN.pdf)
- [docs/decisions](../decisions) — [0000-template.md](../decisions/0000-template.md), [0001-record-decisions.md](../decisions/0001-record-decisions.md), [0002-monorepo-folder-structure.md](../decisions/0002-monorepo-folder-structure.md), [0002-render-free-hosting.md](../decisions/0002-render-free-hosting.md), [0003-branch-names-from-jira-tickets.md](../decisions/0003-branch-names-from-jira-tickets.md), [0004-copilot-reads-jira-via-mcp.md](../decisions/0004-copilot-reads-jira-via-mcp.md), [0005-embedding-model-qwen3.md](../decisions/0005-embedding-model-qwen3.md), [0006-documentsync-procedure.md](../decisions/0006-documentsync-procedure.md), [0007-backend-framework-fastapi.md](../decisions/0007-backend-framework-fastapi.md), [0008-database-provider.md](../decisions/0008-database-provider.md), [0009-database-type.md](../decisions/0009-database-type.md), [0010-chunk-delegated-regulations-by-article.md](../decisions/0010-chunk-delegated-regulations-by-article.md), [0011-database-schema.md](../decisions/0011-database-schema.md), [0012-frontend-framework-and-hosting.md](../decisions/0012-frontend-framework-and-hosting.md), [0013-parse-pdfs-with-docling.md](../decisions/0013-parse-pdfs-with-docling.md), [README.md](../decisions/README.md)
- [docs/explanation](.) — [README.md](README.md)
- [docs/how-to](../how-to) — [README.md](../how-to/README.md), [deploy-backend-render.md](../how-to/deploy-backend-render.md), [git-spickzettel.md](../how-to/git-spickzettel.md)
- [docs/reference](../reference) — [README.md](../reference/README.md), [ask.md](../reference/ask.md), [chunks.md](../reference/chunks.md)
- [docs/tutorials](../tutorials) — [README.md](../tutorials/README.md), [git-uv-workshop.md](../tutorials/git-uv-workshop.md), [workshop-spielwiese.md](../tutorials/workshop-spielwiese.md)

</details>

<details>
<summary>.github · 11 files</summary>

- [.github/ISSUE_TEMPLATE](../../.github/ISSUE_TEMPLATE) — [.gitkeep](../../.github/ISSUE_TEMPLATE/.gitkeep)
- [.github/agents](../../.github/agents) — [.gitkeep](../../.github/agents/.gitkeep)
- [.github/instructions](../../.github/instructions) — [.gitkeep](../../.github/instructions/.gitkeep)
- [.github/prompts](../../.github/prompts) — [pr-description.prompt.md](../../.github/prompts/pr-description.prompt.md), [start-ticket.prompt.md](../../.github/prompts/start-ticket.prompt.md)
- [.github](../../.github) — [pull_request_template.md](../../.github/pull_request_template.md)
- [.github/skills](../../.github/skills) — [.gitkeep](../../.github/skills/.gitkeep)
- [.github/workflows](../../.github/workflows) — [ci.yml](../../.github/workflows/ci.yml), [deploy.yml](../../.github/workflows/deploy.yml), [evaluate.yml](../../.github/workflows/evaluate.yml), [refresh_search_data.yml](../../.github/workflows/refresh_search_data.yml)

</details>

<details>
<summary>.vscode · 1 files</summary>

- [.vscode](../../.vscode) — [mcp.json](../../.vscode/mcp.json)

</details>
