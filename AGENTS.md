# AGENTS.md

## Jira (Atlassian MCP server)

- Use Jira read-only: search issues, read issues and check their status.
- Never call a tool that writes to Jira or Confluence: do not create, edit, transition, comment on, log work on or link issues, and do not create or edit pages.
- If something in Jira should change, propose the change in the chat. A team member makes it in Jira.

## GitHub (GitHub MCP server)

- Use GitHub read-only: read issues, pull requests, reviews, commits, files and CI status.
- Never call a tool that writes to GitHub: do not create or edit issues or pull requests, comment, review, merge, create branches, or push files.
- Code changes stay in the local workspace. A team member commits, pushes and opens pull requests.
- If something on GitHub should change, propose it in the chat (for a pull request: title and description ready to paste).

## Development principles

The team has varying levels of software development experience. Make it easy for
a teammate to follow a request or document through the code and find the right
place to change a rule.

### Keep the design simple

- Choose the simplest implementation that meets the current requirements.
- Add an abstraction, dependency or configuration option when it solves a
  concrete problem. Avoid building for hypothetical future requirements.
- Prefer direct control flow. A helper should name a meaningful operation,
  isolate a tricky rule or remove duplication.
- Preserve correctness, reliability and document-specific behavior even when
  those require more code. Avoid arbitrary limits on file or function length.

### Keep related code together

- Trace the existing entry point and its callers before adding new code.
- Extend the module that owns the behavior. Create a file when the new code
  has a distinct responsibility that a teammate can name and find.
- Preserve intentional folder boundaries, including folders containing a
  single file. Avoid unrelated file moves during feature work.
- Keep helpers near their callers. Avoid collecting unrelated functions in
  generic modules such as `utils.py` or `helpers.py`.

### Give each shared rule one home

- Look for an existing implementation, client, model or setting before adding
  another one.
- Define shared defaults and limits once. For example, the embedding client
  should own request batching so callers do not set competing batch sizes.
- Share logic when the same rule should change everywhere at once. Keep
  independent rules separate even if their implementations look similar.
  Guidelines and circulars, for example, can recognize different sections.

### Write for the next reader

- Choose names that describe what a function does or a value means. Use `snake_case`
  for new Python functions and variables. Preserve existing public names,
  keyword arguments and external field names unless changing them is in scope.
- Make the main workflow easy to find. Separate local command-line helpers
  from the functions the application calls.
- Use concise docstrings for important contracts, side effects and failure
  behavior. Explain why unusual rules exist, especially PDF repairs and
  citation handling. Skip comments that merely repeat the code.

### Keep changes focused and verifiable

- Preserve behavior outside the requested change. Remove code made obsolete
  by the change after checking callers, tests, scripts and documented commands.
- When changing a shared interface, update affected callers, tests and
  documentation together. Flag any migration needed by other team members.
- Add a regression test for a bug fix. For a refactor, compare behavior before
  and after, including relevant failure cases.
- Run the relevant tests and report what passed, what was skipped and why.
  Use fixtures or simulated services for tests that would write to live data.
- Explain the change and any significant trade-offs. For bug fixes, explain
  the root cause and how the regression test covers it.

## Backend architecture

Start in [the backend package](backend/src/compliance_search/).

- [api](backend/src/compliance_search/api/) handles HTTP requests and responses.
- [clients](backend/src/compliance_search/clients/) handles external services
  and their configuration.
- [ingestion](backend/src/compliance_search/ingestion/README.md) prepares
  documents for search.
- [query](backend/src/compliance_search/query/) handles questions, retrieval
  and answer generation.
- [models.py](backend/src/compliance_search/models.py) defines shared request,
  response and chunk models. Keep ingestion-only models inside ingestion.

Follow the ingestion stages in order.

1. **Download** retrieves active documents and their PDFs.
2. **Parse** extracts ordered elements and repairs PDF layout problems.
3. **Chunk** applies document-specific rules to produce citable passages.
4. **Index** embeds passages and updates the search database.

Keep orchestration in `ingestion/sync/`. The verification viewer should use
the same parsing and chunking rules as ingestion. Keep viewer diagnostics
out of the normal ingestion path.
