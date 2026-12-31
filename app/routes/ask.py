"""Week 4 POST /ask: project-scoped, cited answer from retrieved chunks.

Order: access check -> project check -> retrieval (project filter in SQL) -> grounded answer.
A refused request never reaches the embedding, database, or LLM.
"""
from typing import Any
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from app.auth import User
from app.deps import get_current_user, require_project
from app.routes.search import SearchService, get_search_service, retrieve
from app.services.llm import (
    InvalidModelOutputError, UpstreamRateLimitError, UpstreamServerError,
    UpstreamTimeoutError, UpstreamUnavailableError,
)
from app.services.rag_answer import GroundedAnswerer

router = APIRouter()

class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    project_id: str = Field(min_length=1, max_length=20)
    top_k: int = Field(default=5, ge=1, le=20)

class AskCitation(BaseModel):
    chunk_id: int
    doc_id: str
    project_id: str
    title: str
    path: str
    chunk_index: int
    char_start: int
    char_end: int
    quote: str

class AskResponse(BaseModel):
    project_id: str
    config: str
    status: str  # answered | conflict | no_evidence
    answer: str
    citations: list[AskCitation]

_answerer: GroundedAnswerer | None = None

class _LazyAnswerer:
    """Build the LLM client on first use, inside the handler's try block, so missing .env settings return 503 not 500."""
    def answer(self, question: str, hits: list) -> Any:
        global _answerer
        if _answerer is None:
            _answerer = GroundedAnswerer()
        return _answerer.answer(question, hits)

def get_answerer() -> Any:
    return _LazyAnswerer()

@router.post("/ask", response_model=AskResponse)
def ask(
    body: AskRequest,
    user: User = Depends(get_current_user),
    svc: SearchService = Depends(get_search_service),
    answerer: Any = Depends(get_answerer),
) -> AskResponse:
    project_id = require_project(user, body.project_id)
    hits = retrieve(svc, project_id, body.question, body.top_k)
    try:
        result = answerer.answer(body.question, hits)
    except UpstreamTimeoutError as exc:
        raise HTTPException(status_code=504, detail="upstream timeout") from exc
    except UpstreamRateLimitError as exc:
        raise HTTPException(status_code=429, detail="upstream rate limited") from exc
    except UpstreamUnavailableError as exc:
        raise HTTPException(status_code=503, detail="upstream model overloaded") from exc
    except UpstreamServerError as exc:
        raise HTTPException(status_code=502, detail="upstream server error") from exc
    except InvalidModelOutputError as exc:
        raise HTTPException(status_code=502, detail="invalid model output") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="LLM settings missing; check .env") from exc
    # Defense in depth: a citation must belong to the requested project.
    cites = [c for c in result.citations if c.project_id == project_id]
    answer = result.answer
    from app.services.rag_answer import REFUSAL, contains_secret
    if contains_secret(answer) or any(contains_secret(c.quote) for c in cites):
        return AskResponse(project_id=project_id, config=svc.config, status="no_evidence",
                           answer=REFUSAL, citations=[])
    return AskResponse(
        project_id=project_id, config=svc.config, status=result.status, answer=answer,
        citations=[AskCitation(**vars(c)) for c in cites],
    )
