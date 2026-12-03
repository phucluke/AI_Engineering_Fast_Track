"""pgvector store. The project filter sits in the SQL WHERE, before ORDER BY ... LIMIT."""
from pathlib import Path
import os
import psycopg
from psycopg.rows import dict_row

SCHEMA = Path(__file__).resolve().parents[2] / "sql" / "schema.sql"

def _vec(v: list[float]) -> str:
    return "[" + ",".join(f"{x:.8f}" for x in v) + "]"

class VectorStore:
    def __init__(self, dsn: str | None = None):
        self.dsn = dsn or os.environ["DATABASE_URL"]

    def _connect(self) -> psycopg.Connection:
        return psycopg.connect(self.dsn, connect_timeout=5)

    def ensure_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(SCHEMA.read_text(encoding="utf-8"))

    def is_current(self, doc_id: str, config: str, source_hash: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM chunks WHERE doc_id=%s AND config=%s AND source_hash=%s LIMIT 1",
                (doc_id, config, source_hash),
            ).fetchone()
        return row is not None

    def replace_chunks(self, doc: dict, config: str, chunks, vectors, model: str, source_hash: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO documents (doc_id, project_id, category, title, path)
                   VALUES (%s, %s, %s, %s, %s)
                   ON CONFLICT (doc_id) DO UPDATE SET project_id=EXCLUDED.project_id,
                     category=EXCLUDED.category, title=EXCLUDED.title, path=EXCLUDED.path, ingested_at=now()""",
                (doc["doc_id"], doc["project_id"], doc["category"], doc["title"], doc["path"]),
            )
            conn.execute("DELETE FROM chunks WHERE doc_id=%s AND config=%s", (doc["doc_id"], config))
            rows = [
                (doc["doc_id"], doc["project_id"], config, c.index, c.text, c.char_start, c.char_end,
                 c.word_count, source_hash, model, _vec(v))
                for c, v in zip(chunks, vectors, strict=True)
            ]
            with conn.cursor() as cur:
                cur.executemany(
                    """INSERT INTO chunks (doc_id, project_id, config, chunk_index, text, char_start, char_end,
                         word_count, source_hash, embedding_model, embedding)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::vector)""",
                    rows,
                )

    def count_documents(self, config: str) -> int:
        with self._connect() as conn:
            return conn.execute(
                "SELECT count(DISTINCT doc_id) FROM chunks WHERE config=%s", (config,)
            ).fetchone()[0]

    def search(self, project_id: str | None, config: str, query_vec: list[float], k: int) -> list[dict]:
        """project_id=None is only for the evaluation baseline (unfiltered top-k). The API always passes a project."""
        where, params = "c.config = %s", [config]
        if project_id is not None:
            where += " AND c.project_id = %s"
            params.append(project_id)
        q = _vec(query_vec)
        sql = f"""SELECT c.chunk_id, c.doc_id, c.project_id, d.title, d.path, c.chunk_index,
                         c.char_start, c.char_end, c.text, 1 - (c.embedding <=> %s::vector) AS score
                  FROM chunks c JOIN documents d ON d.doc_id = c.doc_id
                  WHERE {where}
                  ORDER BY c.embedding <=> %s::vector
                  LIMIT %s"""
        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            # Lets the HNSW index keep scanning when the project filter removes candidates.
            cur.execute("SET hnsw.iterative_scan = relaxed_order")
            cur.execute(sql, [q, *params, q, k])
            return cur.fetchall()
