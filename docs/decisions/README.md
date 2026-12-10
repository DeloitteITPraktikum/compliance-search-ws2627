# Decision records

Every technology choice gets a short record: what you chose, what else you looked at, and why.
That holds if you take our recommended stack too.

## Rules

1. Copy [`0000-template.md`](0000-template.md) to the next free number: `0001-…`, `0002-…`.
2. Name the file after the decision, not the topic: `0003-vector-store-supabase.md`, not `0003-database.md`.
3. One decision per record. Half a page is enough.
4. Once a record is `Accepted`, do not edit it. To change course, write a new record that supersedes it, and set the old one's status to `Superseded by 00NN`. That status line is the only edit allowed.
5. Merge each record through a reviewed pull request, like code.

## Records

| No. | Decision | Status |
|---|---|---|
| [0001](0001-record-decisions.md) | We record decisions in this folder | Accepted |
| [0002](0002-monorepo-folder-structure.md) | One repository with a fixed top-level layout | Proposed |
| [0003](0003-branch-names-from-jira-tickets.md) | Name branches after their Jira ticket | Proposed |
| [0004](0004-copilot-reads-jira-via-mcp.md) | Copilot reads Jira and GitHub through MCP servers | Proposed |
| [0005](0005-embedding-model-qwen3.md) | Embed chunks with qwen3-embedding through the gateway | Proposed |
| [0006](0006-documentsync-procedure.md) | Document sync via GitHub Actions cron and python script | Proposed |
| [0007](0007-backend-framework-fastapi.md) | The backend is a FastAPI app served by uvicorn | Proposed |
| [0008](0008-database-provider.md) | The database provider is Supabase with pgvector and | Proposed |
| [0009](0009-database-type.md) | The database type is a relational database (PostgreSQL) | Proposed |
| [0010](0010-chunk-delegated-regulations-by-article.md) | Chunk Delegated Regulations by article and recital | Proposed |
| [0011](0011-database-schema.md) | Database schema with documents bucket & table and chunks table | Proposed |
| [0012](0012-frontend-framework-and-hosting.md) | Frontend framework: Next.js and hosting provider: Vercel (preferred) | Proposed |
| [0013](0013-parse-pdfs-with-docling.md) | Parse the regulatory PDFs with Docling | Proposed |
