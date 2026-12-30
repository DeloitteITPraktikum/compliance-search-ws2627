# Frontend

RegLens is the web interface of Compliance Search, built with Next.js, React and TypeScript.
Why Next.js and Vercel: [decision 0012](../docs/decisions/0012-frontend-framework-and-hosting.md).

## Requirements

- Node.js 22.13+ with npm for the Next.js and ESLint scripts

## Start locally

The landing page and its examples run entirely in the browser. For live searches,
also start [FastAPI](../docs/reference/ask.md#start-the-app) on port 8000 and sign in
with a Compliance Search account.
`frontend_config.ts` points local development to `http://127.0.0.1:8000` and
production builds to the deployed Render backend. To use another backend, set
`BACKEND_URL` in `frontend/.env.local` locally or in the Vercel Project
Environment Variables, then restart or redeploy.

From the repository root, in a second terminal if FastAPI is running:

    cd frontend
    npm ci
    npm run dev

Then open http://localhost:3000. Stop the server with `Ctrl + C`.
Sign in on the search page with an account created by an admin. For a fresh
database, the initial admin is configured with `ADMIN_USERNAME` and
`ADMIN_PASSWORD` in `setup/.env`.

## Other commands

| Command | What it does |
|---|---|
| `npm run build` | Builds the production version. Run it before a pull request: if it builds here, it builds on Vercel |
| `npm start` | Runs the built version locally |
| `npm run lint` | Checks the code with ESLint |
| `npm run test:landing` | Runs the landing page and search integration tests against the production build |

## Landing page

The [landing page](app/page.tsx) shares [example questions](app/sources.tsx) with
the search workspace. Selecting one of the six sources next to the § shows a
prepared example. The search link in the header then opens that question as
an editable draft. The footer opens a blank search. Both links keep the language.

The [story](app/landing/story.tsx) follows one [two-source example](app/landing/example.ts).
The [scroll animation](app/landing/animate-story.js) moves from the question
through the document search to a read-only answer. The page images in
[public/landing](public/landing) illustrate the cited editions. Their highlight
coordinates are percentages of those images. Update them together if the
example changes. Short viewports and reduced motion use a stacked layout.

### Browser tests

Install the Playwright browsers once after `npm ci`. Rebuild after changing the page.

    npx playwright install chromium firefox webkit
    npm run build
    npm run test:landing

The [browser tests](tests/) start a temporary server on port 3198 and
simulate the API responses. They require no backend, credentials or live data.
To run one engine, use `npm run test:landing -- --project=chromium`.

## From landing page to evidence

1. Only submitting the form in [the search tool](app/search/page.tsx) at
   `/search` runs a search.
2. The tool sends the question and the ID of the open chat to [`POST /ask`](../docs/reference/ask.md).
   Each question is independent. The backend saves it with its answer, and the
   [history](app/search/chat-history.tsx) in the sidebar lists, opens and deletes the
   user's [saved chats](../docs/reference/ask.md#saved-chats).
3. Clicking a number opens the [source panel](app/search/source-panel.tsx) with the
   corresponding entry from that answer's citations. It loads the edition and legal
   notice from `GET /documents/{document_id}` and the original PDF from
   `GET /documents/{document_id}/file`. Both requests carry the access token. Links cannot
   send it, so the preview and the PDF link share one download as a blob URL.
4. The [PDF preview](app/search/citation-pdf.tsx) uses React-PDF and PDF.js to
   find the quote on the passage's pages and center it. Scrolling away reveals a return button.
   If the text cannot be matched, the button returns to the middle of the cited
   page. The [preview test](tests/citation-pdf.spec.ts) uses the German DORA PDF
   from the repository.

[Next.js rewrites](next.config.ts) forward `/ask`, `/auth/*`, `/chats`, and source requests
to FastAPI. `BACKEND_URL` is the only frontend-specific environment variable
currently used. Keep `GATEWAY_KEY`, `SUPABASE_API_KEY`, `JWT_SECRET` and admin
credentials on the backend; do not add them to frontend environment variables.
