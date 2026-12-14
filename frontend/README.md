# Frontend

RegLens is the web interface of Compliance Search, built with Next.js, React and TypeScript.
Why Next.js and Vercel: [decision 0012](../docs/decisions/0012-frontend-framework-and-hosting.md).

## Requirements

- Node.js 20.19+, 22.13+ or 24+ with npm for the Next.js and ESLint scripts

## Start locally

Start [FastAPI](../docs/reference/ask.md#start-the-app) on port 8000 first.
In a second terminal, from the repository root:

    cd frontend
    npm ci
    npm run dev

Then open http://localhost:3000. Stop the server with `Ctrl + C`.

## Other commands

| Command | What it does |
|---|---|
| `npm run build` | Builds the production version. Run it before a pull request: if it builds here, it builds on Vercel |
| `npm start` | Runs the built version locally |
| `npm run lint` | Checks the code with ESLint |

## From landing page to evidence

1. The [landing page](app/page.tsx) at `/` opens [the search tool](app/search/page.tsx) at
   `/search`. A topic fills in an editable question. Only submitting the form runs a search.
2. The tool sends `{"question":"…"}` to [`POST /ask`](../docs/reference/ask.md).
   Each question is independent. Earlier answers only live in the open workspace.
3. Clicking a number opens the [source panel](app/search/source-panel.tsx) with the
   corresponding entry from that answer's citations. It loads the edition and legal
   notice from `GET /documents/{document_id}` and the original PDF from
   `GET /documents/{document_id}/file`.

[Next.js rewrites](next.config.ts) forward these paths to FastAPI on
`http://127.0.0.1:8000`. Set `BACKEND_URL` to another backend base URL before
starting development or building for production. Only the Python backend needs
the gateway and database keys.
