
# Deploy Backend on Render

## Setup

We use Render Free to host our FastAPI backend as a Docker container.

- Service: compliance-search-ws2627
- Root Directory: backend
- Runtime: Docker
- Port: 8000
- Plan: Free

## Deployment

1. Connect the GitHub repository to Render.
2. Select the branch with the Dockerfile.
3. Set `backend` as the Root Directory.
4. Choose Docker as the runtime and select the Free plan.
5. Add `PORT=8000` under Environment Variables.
6. Deploy the service.

Before deployment, set these values under the Render service's Environment:

- `GATEWAY_KEY`
- `SUPABASE_API_KEY` (the Supabase service-role key)
- `JWT_SECRET` (generate a unique value with `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`)
- `ADMIN_USERNAME` and `ADMIN_PASSWORD` to bootstrap the first admin

The admin account is created only when the users table has no admin. Apply the
[database migrations](../reference/document-synchronization.md#deployment),
including the [users table migration](../../db/migrations/20261214120000_create_users.sql)
and the [chats migration](../../db/migrations/20261228140000_create_chats.sql),
before starting the service. Check `DEFAULT_DATABASE_API_URL` in
[backend_config.py](../../backend/src/compliance_search/backend_config.py).

On Vercel, the frontend defaults to this Render service for production. Set
`BACKEND_URL` in Vercel only if deploying to a different backend. The login
route is forwarded through the Next.js server, so the browser does not need
direct CORS access to Render.

## Backend URL

https://compliance-search-ws2627.onrender.com


