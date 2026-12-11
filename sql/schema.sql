-- Week 3 schema: documents + chunks with pgvector embeddings.
-- Applied by app/rag/store.py::VectorStore.ensure_schema (idempotent).
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS documents (
  doc_id       TEXT PRIMARY KEY,
  project_id   TEXT NOT NULL,
  category     TEXT NOT NULL,
  title        TEXT NOT NULL,
  path         TEXT NOT NULL,
  ingested_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS chunks (
  chunk_id        BIGSERIAL PRIMARY KEY,
  doc_id          TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
  project_id      TEXT NOT NULL,          -- copied from documents; the filter column
  config          TEXT NOT NULL,          -- chunking config, e.g. w400o60
  chunk_index     INT NOT NULL,
  text            TEXT NOT NULL,
  char_start      INT NOT NULL,           -- offsets into the source file (citation)
  char_end        INT NOT NULL,
  word_count      INT NOT NULL,
  source_hash     TEXT NOT NULL,          -- sha256(file bytes + config); detects stale rows
  embedding_model TEXT NOT NULL,
  embedding       vector(1536) NOT NULL,
  UNIQUE (doc_id, config, chunk_index)
);

-- Btree for the project/config filter; HNSW for approximate cosine search.
CREATE INDEX IF NOT EXISTS chunks_project_config_idx ON chunks (project_id, config);
CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw ON chunks USING hnsw (embedding vector_cosine_ops);
