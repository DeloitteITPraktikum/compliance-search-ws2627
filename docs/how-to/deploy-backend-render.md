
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

Set `GATEWAY_KEY` and `SUPABASE_API_KEY` as Render secrets before deployment. Check `DEFAULT_DATABASE_API_URL` in [backend_config.py](../../backend/src/compliance_search/backend_config.py) and the [database migrations](../reference/document-synchronization.md#deployment).

## Backend URL

https://compliance-search-ws2627.onrender.com

## Testing

We tested the deployed backend with the following request:

    curl -X POST https://compliance-search-ws2627.onrender.com/ask \
      -H "Content-Type: application/json" \
      -d '{"question":"How often must TLPT run?"}'

The request returned HTTP 200 with the expected JSON response.

The earlier deployment check used a fixed example answer. Repeat it with the configured gateway and search index after deploying the pipeline.

The Docker container has not been tested locally yet.
