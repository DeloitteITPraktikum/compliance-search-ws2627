"""The FastAPI app with POST /ask and the login and user routes.

Start it from `backend/`:

    uv run --env-file ../setup/.env uvicorn compliance_search.api.app:app --port 8000
"""
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse

from compliance_search.api.auth_routes import router as auth_router
from compliance_search.auth.bootstrap import ensure_initial_admin
from compliance_search.auth.dependencies import get_current_user
from compliance_search.auth.user_store import StoredUser
from compliance_search.query.answer.answer_pipeline import answer_question
from compliance_search.models import AskRequest, AskResponse

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    ensure_initial_admin()
    yield


app = FastAPI(title="Compliance Search", lifespan=lifespan)
app.include_router(auth_router)


@app.exception_handler(Exception)
async def internal_error(request: Request, exc: Exception) -> JSONResponse:
    """Answer with JSON instead of crashing. The details go to the log, not to the client."""
    logger.exception("Unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.post("/ask")
def ask(request: AskRequest, _user: Annotated[StoredUser, Depends(get_current_user)]) -> AskResponse:
    """Needs a logged-in user of any role. Send the token as `Authorization: Bearer <token>`."""
    return answer_question(request.question)
