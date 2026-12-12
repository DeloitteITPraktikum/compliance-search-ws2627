# How Compliance Search works

Start with the input you care about. **A question** enters the web API. **A PDF** enters a separate nightly job that prepares searchable passages. Today the API still returns a fixed example. The two paths have yet to meet.

## What happens when someone asks a question?

1. [AskRequest](../../backend/src/compliance_search/models.py) trims the question and rejects empty input.
2. [ask()](../../backend/src/compliance_search/api/app.py) handles `POST /ask`. Its import tells you which version of `answer_question()` actually runs.
3. [placeholder.py](../../backend/src/compliance_search/query/answer/placeholder.py) always returns “At least every 3 years.” with the same example citation and retrieved passage. [test_ask.py](../../backend/tests/test_ask.py) checks the response format and error handling. It cannot tell you whether the answer fits the question.

Three experiments illustrate pieces of the future answer flow. **None runs during an API request.**

| Experiment | What it actually does |
|---|---|
| [firstanswer.py](../../backend/src/compliance_search/query/answer/firstanswer.py) | Turns a question into an embedding, a list of numbers representing its meaning. Prints that vector as the answer and uses example sources. |
| [vector_search.py](../../backend/src/compliance_search/query/retrieval/vector_search.py) | Embeds a question and calls [match_chunks](../../db/migrations/20261203000200_match_chunks.sql) in Supabase. Returns ranked chunk IDs. |
| [prompt_check.py](../../backend/src/compliance_search/query/answer/prompt_check.py) | Gives a language model one hard-coded passage and checks whether it cites a source or declines to answer. |

The missing connection is easiest to see at the search result. An ID identifies a passage. To answer from it, the app still needs to load its text and source details, give the passages to the model, and map the result back to [AskResponse](../../backend/src/compliance_search/models.py).

## How does a PDF become searchable?

The [nightly workflow](../../.github/workflows/refresh_search_data.yml) calls [refreshSearchData()](../../backend/src/compliance_search/ingestion/sync/refresh_search_data.py). It makes two decisions about each PDF.

1. **Does Supabase need a new copy?** [syncDocuments()](../../backend/src/compliance_search/ingestion/sync/sync_documents.py) compares the source hash with the stored hash and checks whether the file exists. It refreshes document metadata while preserving the last successful indexing state.
2. **Does the search index need rebuilding?** [updateChunks()](../../backend/src/compliance_search/ingestion/sync/update_chunks.py) loads active documents, document statuses and stored chunk metadata. It removes chunks for inactive documents even on an otherwise idle run. For each supported active document, it checks the PDF hash, relevant metadata and chunker version through a fingerprint. A matching fingerprint, a known PDF hash and the expected positive chunk count let it skip the PDF download from Supabase.

For each document that needs indexing, the job finishes these steps before downloading the next PDF.

| Step | What happens |
|---|---|
| [downloadPdf()](../../backend/src/compliance_search/clients/rest/database_api.py) | The job fetches the PDF from Supabase Storage and verifies its SHA-256 hash when available. |
| [parseDocument()](../../backend/src/compliance_search/ingestion/parsing/main.py) | Docling extracts elements in reading order with page information. The job creates one converter on first use and reuses it across PDFs. |
| [chunkDocument()](../../backend/src/compliance_search/ingestion/chunking/main.py) | The chunker builds [citable passages](../reference/chunks.md) with source details, quotation text and context for embedding. |
| [updateDocument()](../../backend/src/compliance_search/ingestion/indexing/store_chunks.py) | The indexer embeds new chunks and those whose text hash or chunker version changed. It patches metadata such as page numbers separately, then removes obsolete chunks. |
| [markIndexed()](../../backend/src/compliance_search/ingestion/sync/update_chunks.py) | After storage succeeds, the job saves the fingerprint and chunk count together. |

If a document fails, the job continues and reports the failure at the end. Completed writes remain in Supabase. See [synchronization and recovery](../reference/document-synchronization.md) for retry and forced processing behavior.

**Example.** In [test_chunk_document()](../../backend/tests/test_pipeline_main.py), the input contains “Whereas”, a numbered recital, “Article 1” and “Subject matter”. The chunker produces two passages, “Recital 1” and “Article 1”. Both keep the same document ID. A long article can span several chunks while keeping its article label.

The [ingestion guide](../../backend/src/compliance_search/ingestion/README.md) also describes running individual steps with local files. That lets you inspect the parser output and rerun chunking without parsing PDFs again. **Indexing and the full refresh write to the live database.** The tests below can be run without refreshing it.

## Where should I look first?

| Symptom or task | Start here | Check with |
|---|---|---|
| Every question gets the same answer | [API import](../../backend/src/compliance_search/api/app.py) and [placeholder](../../backend/src/compliance_search/query/answer/placeholder.py) | [API tests](../../backend/tests/test_ask.py) |
| The search demo returns too few matches | [Similarity threshold and result limit](../../backend/src/compliance_search/query/retrieval/vector_search.py) | [Search tests](../../backend/tests/test_vector_search.py) |
| Text is already missing before chunking | [PDF parser](../../backend/src/compliance_search/ingestion/parsing/parser.py) | [Heading tests](../../backend/tests/test_docling_parser_headings.py) |
| An article ends up in the wrong section | [label_sections()](../../backend/src/compliance_search/ingestion/chunking/sections.py), then [article_units()](../../backend/src/compliance_search/ingestion/chunking/units/articles.py) | [Regulation tests](../../backend/tests/test_regulation_chunking.py) |
| A passage is too long or loses context | [Chunk construction](../../backend/src/compliance_search/ingestion/chunking/chunks.py) | [Chunk trace tests](../../backend/tests/test_chunking_trace.py) |
| Old passages still appear after a refresh | [selectChunkUpdates() and findStaleChunkIds()](../../backend/src/compliance_search/ingestion/indexing/store_chunks.py) | [Indexing tests](../../backend/tests/test_store_chunks.py) |

For a different document format, [trace_elements()](../../backend/src/compliance_search/ingestion/chunking/chunker.py) shows which rules apply. It records how each input element became part of a section, a citable unit and finally a chunk. The [verification viewer](../../backend/src/compliance_search/ingestion/README.md#view-and-verify-the-output) shows those decisions alongside the PDF.
