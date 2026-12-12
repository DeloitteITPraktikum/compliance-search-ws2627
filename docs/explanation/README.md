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

The [nightly workflow](../../.github/workflows/refresh_search_data.yml) calls [refreshSearchData()](../../backend/src/compliance_search/ingestion/sync/refresh_search_data.py). It first [syncs PDF files and metadata](../../backend/src/compliance_search/ingestion/sync/sync_documents.py) from the document API into Supabase. Then [updateChunks()](../../backend/src/compliance_search/ingestion/sync/update_chunks.py) connects four steps in memory.

| Step | What passes to the next step |
|---|---|
| [fetchActiveDocuments()](../../backend/src/compliance_search/ingestion/downloading/download.py) | PDF bytes and metadata for each active, supported document |
| [parseDocuments()](../../backend/src/compliance_search/ingestion/parsing/main.py) | Docling elements in reading order, such as a heading, a paragraph or a table, with page information |
| [chunkDocuments()](../../backend/src/compliance_search/ingestion/chunking/main.py) | Citable passages called [chunks](../../backend/src/compliance_search/models.py). Each has source details, text for quotations and context-enriched text for embedding. |
| [updateAllChunks()](../../backend/src/compliance_search/ingestion/indexing/store_chunks.py) | Stored rows in Supabase. This step embeds new or changed passages and removes obsolete rows. |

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
| Old passages still appear after a refresh | [selectChunksToStore() and findStaleChunkIds()](../../backend/src/compliance_search/ingestion/indexing/store_chunks.py) | [Indexing tests](../../backend/tests/test_store_chunks.py) |

For a different document format, [trace_elements()](../../backend/src/compliance_search/ingestion/chunking/chunker.py) shows which rules apply. It records how each input element became part of a section, a citable unit and finally a chunk. The [verification viewer](../../backend/src/compliance_search/ingestion/README.md#view-and-verify-the-output) shows those decisions alongside the PDF.
