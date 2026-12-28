"""The FastAPI app with POST /ask, the login and user routes and the saved chats.

Start it from `backend/`:

    uv run --env-file ../setup/.env uvicorn compliance_search.api.app:app --port 8000
"""
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

import requests
from fastapi import FastAPI, HTTPException, Path, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from compliance_search.api.auth_routes import router as auth_router
from compliance_search.api.chat_routes import router as chat_router
from compliance_search.auth.bootstrap import ensure_initial_admin
from compliance_search.auth.dependencies import get_current_user
from compliance_search.auth.user_store import StoredUser
from compliance_search.query.answer.answer_pipeline import answer_question
from compliance_search.chats import chat_store
from compliance_search.backend_config import DOCUMENTS_TABLE
from compliance_search.clients.clients_config import load_database_api_settings
from compliance_search.clients.rest.database_api import create_database_session, download_pdf, search_table_rows
from compliance_search.clients.rest.general_rest_api import RestApiError
from compliance_search.models import AskRequest, AskResponse
from compliance_search.query.answer.answer_pipeline import answer_question

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    ensure_initial_admin()
    yield


app = FastAPI(title="Compliance Search", lifespan=lifespan)
app.include_router(auth_router)
app.include_router(chat_router)


@app.exception_handler(Exception)
async def internal_error(request: Request, exc: Exception) -> JSONResponse:
    """Answer with JSON instead of crashing. The details go to the log, not to the client."""
    logger.exception("Unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.post("/ask")
def ask(
    request: AskRequest, response: Response, user: Annotated[StoredUser, Depends(get_current_user)],
) -> AskResponse:
    """Needs a logged-in user of any role. Send the token as `Authorization: Bearer <token>`.

    With a `chat_id` the question and answer are saved to that chat. A failed
    save does not withhold the answer, the `X-Chat-Saved` header reports it.
    """
    answer = answer_question(request.question)
    if request.chat_id is not None:
        try:
            chat_store.save_turn(user.username, request.chat_id, request.question, answer)
            response.headers["X-Chat-Saved"] = "true"
        except RestApiError:
            logger.exception("Saving the chat turn failed")
            response.headers["X-Chat-Saved"] = "false"
    return answer


# Restrict the ID before it becomes part of a database filter and a storage path.
DocumentId = Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]+$")]


class SourceMetadata(BaseModel):
    id: str
    title: str
    version_date: str
    attribution: str
    binding_note: str


@contextmanager
def database_session() -> Iterator[tuple[requests.Session, str]]:
    """Open Supabase for one source request and report its failures as 502."""
    settings = load_database_api_settings()
    if not settings.supabaseApiKey:
        raise HTTPException(status_code=503, detail="Document storage not configured")
    try:
        with create_database_session(settings.supabaseApiKey) as session:
            yield session, settings.supabaseUrl
    except RestApiError as exc:
        logger.exception("Document request failed")
        raise HTTPException(status_code=502, detail="Document unavailable") from exc


def load_source(session: requests.Session, supabase_url: str, document_id: str) -> SourceMetadata:
    """Read the synced metadata. Unknown documents give 404, deleted ones 410."""
    columns = ",".join([*SourceMetadata.model_fields, "status"])
    rows = search_table_rows(
        session, supabase_url, DOCUMENTS_TABLE, {"id": f"eq.{document_id}"}, columns=columns, limit=1,
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Document unavailable")
    if rows[0]["status"] == "deleted":
        raise HTTPException(status_code=410, detail="Document deleted")
    return SourceMetadata.model_validate(rows[0])


@app.get("/documents/{document_id}", dependencies=[Depends(get_current_user)])
def source(document_id: DocumentId) -> SourceMetadata:
    with database_session() as (session, supabase_url):
        return load_source(session, supabase_url, document_id)


@app.get(
    "/documents/{document_id}/file",
    dependencies=[Depends(get_current_user)],
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
def source_pdf(document_id: DocumentId) -> Response:
    with database_session() as (session, supabase_url):
        load_source(session, supabase_url, document_id)
        pdf = download_pdf(session, supabase_url, document_id)
    if not pdf.startswith(b"%PDF-"):
        raise HTTPException(status_code=502, detail="Invalid PDF")
    return Response(pdf, media_type="application/pdf", headers={"X-Content-Type-Options": "nosniff"})
