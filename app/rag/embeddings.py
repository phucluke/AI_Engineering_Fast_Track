"""Embedding client for any OpenAI-compatible /embeddings endpoint (OpenAI or OpenRouter)."""
import os
from openai import OpenAI
from app.openai_settings import resolve_openai
from app.observability import record_openai_usage

EMBED_DIM = 1536  # must match vector(1536) in sql/schema.sql
DEFAULT_EMBEDDING_MODEL = "text-embedding-3-small"

class EmbeddingError(Exception):
    """Embedding upstream failed after SDK retries, or returned a wrong shape."""

class OpenAIEmbedder:
    def __init__(self, client=None, model: str | None = None, batch_size: int = 64):
        if client is None:
            s = resolve_openai()
            client = OpenAI(
                api_key=s["api_key"],
                base_url=s["base_url"],
                default_headers=s["default_headers"] or None,
                timeout=s["timeout"],
                max_retries=s["max_retries"],
            )
        self.client = client
        self.model = model or os.environ.get("OPENAI_EMBEDDING_MODEL", "").strip() or DEFAULT_EMBEDDING_MODEL
        self.batch_size = batch_size

    def embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        try:
            for i in range(0, len(texts), self.batch_size):
                resp = self.client.embeddings.create(model=self.model, input=texts[i:i + self.batch_size])
                record_openai_usage(resp, embed=True)
                out.extend(d.embedding for d in sorted(resp.data, key=lambda d: d.index))
        except Exception as exc:
            # Do not echo the SDK message: it can contain request details.
            raise EmbeddingError(type(exc).__name__) from exc
        if len(out) != len(texts) or any(len(v) != EMBED_DIM for v in out):
            raise EmbeddingError(f"expected {len(texts)} vectors of dim {EMBED_DIM}")
        return out
