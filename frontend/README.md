# Frontend

The web interface of Compliance Search, built with Next.js (App Router, TypeScript, Tailwind CSS) and hosted on Vercel.
Why Next.js and Vercel: [decision 0012](../docs/decisions/0012-frontend-framework-and-hosting.md).

## Requirements

- Node.js 20.9 or newer (the current LTS works), with npm

## Start locally

From the repository root:

    cd frontend
    npm install
    npm run dev

Then open http://localhost:3000. Stop the server with `Ctrl + C`.

## Other commands

| Command | What it does |
|---|---|
| `npm run build` | Builds the production version. Run it before a pull request: if it builds here, it builds on Vercel |
| `npm start` | Runs the built version locally |
| `npm run lint` | Checks the code with ESLint |

## Deployment

The frontend is deployed on Vercel (team account `it-praktikum-deloitte-3220`, Hobby plan) with the Root Directory set to `frontend`.

- A push to `main` updates the production site: URL follows once the repository is connected
- Every pull request gets its own preview link

## Keys

Never put API keys in the frontend: everything in the browser is public. Only the backend holds keys.