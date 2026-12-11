"""Ingest the 15 manifest documents. Shared by scripts/ingest_documents.py and the DB tests."""
from pathlib import Path
import hashlib, json
from app.rag.chunking import chunk_text, config_name, DEFAULT_OVERLAP, DEFAULT_SIZE

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "data/documents/manifest.json"
EXPECTED_DOCS = 15

def load_manifest(path: Path = MANIFEST) -> list[dict]:
    docs = json.loads(path.read_text(encoding="utf-8"))
    if len(docs) != EXPECTED_DOCS:
        raise ValueError(f"manifest has {len(docs)} docs, expected {EXPECTED_DOCS}")
    return docs

def ingest_all(store, embedder, config: str, size: int = DEFAULT_SIZE, overlap: int = DEFAULT_OVERLAP, log=print) -> dict:
    docs = load_manifest()
    skipped = ingested = 0
    for doc in docs:
        raw = (ROOT / doc["path"]).read_bytes()
        digest = hashlib.sha256(raw + config.encode()).hexdigest()
        if store.is_current(doc["doc_id"], config, digest):
            skipped += 1
            log(f"skip {doc['doc_id']} (unchanged, {config})")
            continue
        chunks = chunk_text(raw.decode("utf-8"), size, overlap)
        vectors = embedder.embed([c.text for c in chunks])
        store.replace_chunks(doc, config, chunks, vectors, embedder.model, digest)
        ingested += 1
        log(f"ingest {doc['doc_id']} project={doc['project_id']} chunks={len(chunks)}")
    total = store.count_documents(config)
    return {"config": config, "manifest_docs": len(docs), "ingested": ingested,
            "skipped": skipped, "documents_in_index": total}
