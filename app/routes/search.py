"""Week 3 POST /search: project-scoped top-k chunk retrieval.

The access check runs before any embedding or DB call. The project filter is
applied inside the SQL query, not after top-k.
"""
from typing import Any
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
import psycopg
from app.rag.chunking import DEFAULT_OVERLAP, DEFAULT_SIZE, config_name
from app.rag.embeddings import EmbeddingError, OpenAIEmbedder
from app.rag.store import VectorStore

# Same three projects as app/mock_jira.py. Kept local so this module does not import the mock app.
PROJECTS = {"ALPHA", "BETA", "GAMMA"}

router = APIRouter()

class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    project_id: str = Field(min_length=1, max_length=20)
    top_k: int = Field(default=5, ge=1, le=20)

class SourceRef(BaseModel):
    path: str
    chunk_index: int
    char_start: int
    char_end: int

class SearchHit(BaseModel):
    chunk_id: int
    doc_id: str
    project_id: str
    title: str
    score: float
    text: str
    source: SourceRef

class SearchResponse(BaseModel):
    project_id: str
    config: str
    hits: list[SearchHit]

class SearchService:
    def __init__(self, embedder: Any, store: Any, config: str = config_name(DEFAULT_SIZE, DEFAULT_OVERLAP)):
        self.embedder = embedder
        self.store = store
        self.config = config

_service: SearchService | None = None

def get_search_service() -> SearchService:
    global _service
    if _service is None:
        try:
            _service = SearchService(OpenAIEmbedder(), VectorStore())
        except (RuntimeError, KeyError) as exc:  # missing OPENAI_* or DATABASE_URL in .env: 503, not 500
            raise HTTPException(status_code=503, detail="settings missing; check .env") from exc
    return _service

def retrieve(svc: SearchService, project_id: str, query: str, top_k: int) -> list[SearchHit]:
    """Embed the query, then project-filtered top-k. Shared by POST /search and POST /ask.

    Callers must check access before calling this (no embedding or DB call for refused requests).
    """
    try:
        qvec = svc.embedder.embed([query])[0]
    except EmbeddingError as exc:
        raise HTTPException(status_code=502, detail="embedding upstream error") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="embedding settings missing; check .env") from exc
    try:
        rows = svc.store.search(project_id, svc.config, qvec, top_k)
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="database unavailable") from exc
    # Defense in depth: drop any row outside the requested project even if the store misbehaves.
    rows = [r for r in rows if r["project_id"] == project_id]
    return [
        SearchHit(
            chunk_id=r["chunk_id"], doc_id=r["doc_id"], project_id=r["project_id"], title=r["title"],
            score=round(float(r["score"]), 4), text=r["text"],
            source=SourceRef(path=r["path"], chunk_index=r["chunk_index"],
                             char_start=r["char_start"], char_end=r["char_end"]),
        )
        for r in rows
    ]

@router.post("/search", response_model=SearchResponse)
def search(
    body: SearchRequest,
    x_allowed_project: str | None = Header(default=None),
    svc: SearchService = Depends(get_search_service),
) -> SearchResponse:
    # Access first: a missing or mismatched header is refused before any upstream call.
    if x_allowed_project != body.project_id:
        raise HTTPException(status_code=403, detail="access denied")
    if body.project_id not in PROJECTS:
        raise HTTPException(status_code=404, detail="project not found")
    hits = retrieve(svc, body.project_id, body.query, body.top_k)
    return SearchResponse(project_id=body.project_id, config=svc.config, hits=hits)
