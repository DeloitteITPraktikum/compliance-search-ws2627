"""The FastAPI app with POST /ask and the login and user routes.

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
from compliance_search.auth.bootstrap import ensure_initial_admin
from compliance_search.auth.dependencies import get_current_user
from compliance_search.auth.user_store import StoredUser
from compliance_search.query.answer.answer_pipeline import answer_question
from compliance_search.clients.clients_config import load_document_api_settings
from compliance_search.clients.rest.document_api import download_documents, get_document
from compliance_search.clients.rest.general_rest_api import RestApiError, RestApiHTTPError, start_session
from compliance_search.models import AskRequest, AskResponse
from compliance_search.query.answer.answer_pipeline import answer_question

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


# Restrict the path segment to the document API's ID format before adding the bearer key.
DocumentId = Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]+$")]


class SourceMetadata(BaseModel):
    id: str
    title: str
    version_date: str
    attribution: str
    binding_note: str


@contextmanager
def document_session() -> Iterator[tuple[requests.Session, str]]:
    settings = load_document_api_settings()
    if not settings.gatewayKey:
        raise HTTPException(status_code=503, detail="Document service not configured")
    try:
        with start_session(settings.gatewayKey) as session:
            yield session, settings.docsUrl.rstrip("/")
    except RestApiError as exc:
        if isinstance(exc, RestApiHTTPError) and exc.response is not None:
            if exc.response.status_code in (404, 410):
                raise HTTPException(status_code=exc.response.status_code, detail="Document unavailable") from exc
        logger.exception("Document request failed")
        raise HTTPException(status_code=502, detail="Document unavailable") from exc


@app.get("/documents/{document_id}")
def source(document_id: DocumentId) -> SourceMetadata:
    with document_session() as (session, docs_url):
        metadata = get_document(session, docs_url, document_id)
    if metadata["status"] == "deleted":
        raise HTTPException(status_code=410, detail="Document deleted")
    return SourceMetadata.model_validate(metadata)


@app.get(
    "/documents/{document_id}/file",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
def source_pdf(document_id: DocumentId) -> Response:
    with document_session() as (session, docs_url):
        pdf = download_documents(session, docs_url, document_id)
    if not pdf.startswith(b"%PDF-"):
        raise HTTPException(status_code=502, detail="Invalid PDF")
    return Response(pdf, media_type="application/pdf", headers={"X-Content-Type-Options": "nosniff"})
