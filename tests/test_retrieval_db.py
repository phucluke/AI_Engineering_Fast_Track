"""Retrieval tests against the real pgvector DB (docker compose up -d db).

Skipped automatically when the DB is unreachable. Uses a deterministic hashing
embedder, so these tests check the SQL and ingest logic, not semantic quality.
Quality numbers come from scripts/evaluate_retrieval.py with the real embedder.
"""
from pathlib import Path
import hashlib, math, os, re
import psycopg
import pytest
from dotenv import load_dotenv
ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
from app.rag.chunking import chunk_text
from app.rag.embeddings import EMBED_DIM
from app.rag.ingest import ingest_all
from app.rag.store import VectorStore

DSN = os.environ.get("DATABASE_URL", "postgresql://training:training@localhost:5432/aibootcamp")
TEST_CONFIG_SIZE, TEST_CONFIG_OVERLAP = 400, 60
TEST_CONFIG = f"test_w{TEST_CONFIG_SIZE}o{TEST_CONFIG_OVERLAP}"

def _db_up() -> bool:
    try:
        psycopg.connect(DSN, connect_timeout=2).close()
        return True
    except Exception:
        return False

pytestmark = pytest.mark.skipif(not _db_up(), reason="pgvector DB not reachable (docker compose up -d db)")

class HashEmbedder:
    """Deterministic bag-of-words hashing into 1536 dims. Test-only."""
    model = "hash-test"
    def embed(self, texts):
        out = []
        for t in texts:
            v = [0.0] * EMBED_DIM
            for w in re.findall(r"[a-z0-9]+", t.lower()):
                h = int(hashlib.md5(w.encode()).hexdigest(), 16)
                v[h % EMBED_DIM] += 1.0 if (h >> 1) & 1 else -1.0
            norm = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / norm for x in v])
        return out

@pytest.fixture(scope="module")
def store():
    s = VectorStore(DSN)
    s.ensure_schema()
    yield s
    with psycopg.connect(DSN) as conn:
        conn.execute("DELETE FROM chunks WHERE config = %s", (TEST_CONFIG,))

@pytest.fixture(scope="module")
def ingested(store):
    return ingest_all(store, HashEmbedder(), TEST_CONFIG, TEST_CONFIG_SIZE, TEST_CONFIG_OVERLAP, log=lambda *_: None)

def test_ingest_indexes_all_15_documents(store, ingested):
    assert ingested["manifest_docs"] == 15
    assert store.count_documents(TEST_CONFIG) == 15

def test_reingest_skips_unchanged_documents(store, ingested):
    before = store.count_documents(TEST_CONFIG)
    res = ingest_all(store, HashEmbedder(), TEST_CONFIG, TEST_CONFIG_SIZE, TEST_CONFIG_OVERLAP, log=lambda *_: None)
    assert res["skipped"] == 15 and res["ingested"] == 0
    assert store.count_documents(TEST_CONFIG) == before

@pytest.mark.parametrize("project", ["ALPHA", "BETA", "GAMMA"])
def test_project_filter_returns_only_that_project(store, ingested, project):
    qv = HashEmbedder().embed(["delivery risk and release date"])[0]
    rows = store.search(project, TEST_CONFIG, qv, 5)
    assert len(rows) == 5
    assert {r["project_id"] for r in rows} == {project}

def test_filter_runs_before_top_k(store, ingested):
    # Query equals a BETA chunk, so BETA chunks rank first. Filtering to ALPHA must still
    # return a full top-5 of ALPHA chunks. A post-filter would return none of them.
    beta_chunk = chunk_text((ROOT / "data/documents/REQ-02_beta_release_readiness.md").read_text(encoding="utf-8"))[0]
    qv = HashEmbedder().embed([beta_chunk.text])[0]
    rows = store.search("ALPHA", TEST_CONFIG, qv, 5)
    assert len(rows) == 5
    assert all(r["project_id"] == "ALPHA" for r in rows)

def test_citation_offsets_match_stored_text(store, ingested):
    qv = HashEmbedder().embed(["uat sign-off"])[0]
    for r in store.search("ALPHA", TEST_CONFIG, qv, 5):
        source = (ROOT / r["path"]).read_text(encoding="utf-8")
        assert source[r["char_start"]:r["char_end"]] == r["text"]
