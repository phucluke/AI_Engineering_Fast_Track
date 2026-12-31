"""POST /search API tests with fake embedder and store. No network, no DB."""
import pytest
import psycopg
from fastapi.testclient import TestClient
from app.main import app
from app.rag.embeddings import EmbeddingError
from app.routes.search import SearchService, get_search_service
from auth_helpers import auth

class FakeEmbedder:
    model = "fake"
    def __init__(self, error: Exception | None = None):
        self.error, self.calls = error, 0
    def embed(self, texts):
        self.calls += 1
        if self.error:
            raise self.error
        return [[0.1] * 1536 for _ in texts]

class FakeStore:
    def __init__(self, rows=None, error: Exception | None = None):
        self.rows, self.error, self.calls = rows or [], error, []
    def search(self, project_id, config, qvec, k):
        self.calls.append((project_id, config, k))
        if self.error:
            raise self.error
        return self.rows

def _row(project, doc="REQ-01", idx=0):
    return {"chunk_id": 1, "doc_id": doc, "project_id": project, "title": "t", "path": "p.md",
            "chunk_index": idx, "char_start": 0, "char_end": 10, "text": "UAT date", "score": 0.5}

def _client(embedder, store):
    app.dependency_overrides[get_search_service] = lambda: SearchService(embedder, store, "w400o60")
    return TestClient(app)

@pytest.fixture(autouse=True)
def _reset():
    yield
    app.dependency_overrides.clear()

def test_missing_token_is_refused_before_any_upstream_call():
    emb, store = FakeEmbedder(), FakeStore([_row("ALPHA")])
    r = _client(emb, store).post("/search", json={"query": "uat", "project_id": "ALPHA"})
    assert r.status_code == 401
    assert emb.calls == 0 and store.calls == []

def test_old_project_header_is_not_authentication():
    emb, store = FakeEmbedder(), FakeStore([_row("ALPHA")])
    r = _client(emb, store).post("/search", json={"query": "uat", "project_id": "ALPHA"},
                                 headers={"X-Allowed-Project": "ALPHA"})
    assert r.status_code == 401
    assert emb.calls == 0 and store.calls == []

def test_cross_project_token_mismatch_is_refused():
    emb, store = FakeEmbedder(), FakeStore([_row("BETA")])
    r = _client(emb, store).post("/search", json={"query": "uat", "project_id": "BETA"},
                                 headers=auth("pm-alpha"))
    assert r.status_code == 403
    assert emb.calls == 0 and store.calls == []

def test_unknown_project_is_denied():
    emb, store = FakeEmbedder(), FakeStore()
    r = _client(emb, store).post("/search", json={"query": "uat", "project_id": "ZETA"},
                                 headers=auth("pm-alpha"))
    assert r.status_code == 403 and store.calls == []

@pytest.mark.parametrize("body", [
    {"query": "", "project_id": "ALPHA"},
    {"query": "x", "project_id": "ALPHA", "top_k": 0},
    {"query": "x", "project_id": "ALPHA", "top_k": 21},
    {"project_id": "ALPHA"},
])
def test_invalid_body_is_422(body):
    r = _client(FakeEmbedder(), FakeStore()).post("/search", json=body, headers=auth("pm-alpha"))
    assert r.status_code == 422

def test_success_passes_project_filter_to_store_and_returns_source():
    emb, store = FakeEmbedder(), FakeStore([_row("ALPHA")])
    r = _client(emb, store).post("/search", json={"query": "uat", "project_id": "ALPHA", "top_k": 3},
                                 headers=auth("pm-alpha"))
    assert r.status_code == 200
    body = r.json()
    assert body["config"] == "w400o60" and len(body["hits"]) == 1
    assert body["hits"][0]["source"] == {"path": "p.md", "chunk_index": 0, "char_start": 0, "char_end": 10}
    assert store.calls == [("ALPHA", "w400o60", 3)]

def test_rows_from_other_project_are_dropped_defensively():
    store = FakeStore([_row("ALPHA", "REQ-01"), _row("BETA", "REQ-02")])
    r = _client(FakeEmbedder(), store).post("/search", json={"query": "uat", "project_id": "ALPHA"},
                                            headers=auth("pm-alpha"))
    assert [h["doc_id"] for h in r.json()["hits"]] == ["REQ-01"]

def test_embedding_failure_is_502_without_detail():
    emb = FakeEmbedder(error=EmbeddingError("AuthenticationError"))
    r = _client(emb, FakeStore()).post("/search", json={"query": "uat", "project_id": "ALPHA"},
                                       headers=auth("pm-alpha"))
    assert r.status_code == 502
    assert "AuthenticationError" not in r.text

def test_database_failure_is_503():
    store = FakeStore(error=psycopg.OperationalError("connection refused"))
    r = _client(FakeEmbedder(), store).post("/search", json={"query": "uat", "project_id": "ALPHA"},
                                            headers=auth("pm-alpha"))
    assert r.status_code == 503
    assert "connection refused" not in r.text
