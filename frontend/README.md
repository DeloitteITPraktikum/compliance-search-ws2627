# Frontend

RegLens is the web interface of Compliance Search, built with Next.js, React and TypeScript.
Why Next.js and Vercel: [decision 0012](../docs/decisions/0012-frontend-framework-and-hosting.md).

## Requirements

- Node.js 22.13+ with npm for the Next.js and ESLint scripts

## Start locally

The landing page and its examples run entirely in the browser. For live searches,
also start [FastAPI](../docs/reference/ask.md#start-the-app) on port 8000.
Run these commands from the repository root.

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
2. The tool sends `{"question":"…"}` to [`POST /ask`](../docs/reference/ask.md).
   Each question is independent. Earlier answers only live in the open workspace.
3. Clicking a number opens the [source panel](app/search/source-panel.tsx) with the
   corresponding entry from that answer's citations. It loads the edition and legal
   notice from `GET /documents/{document_id}` and the original PDF from
   `GET /documents/{document_id}/file`.
4. The [PDF preview](app/search/citation-pdf.tsx) uses React-PDF and PDF.js to
   center the quote on the cited page. Scrolling away reveals a return button.
   If the text cannot be matched, the button returns to the middle of the cited
   page. The [preview test](tests/citation-pdf.spec.ts) uses the German DORA PDF
   from the repository.

[Next.js rewrites](next.config.ts) forward these paths to FastAPI on
`http://127.0.0.1:8000`. Set `BACKEND_URL` to another backend base URL before
starting development or building for production. Only the Python backend needs
the gateway and database keys.
