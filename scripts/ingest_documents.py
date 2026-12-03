"""Ingest the 15 manifest documents into pgvector (Week 3).

Usage:
  docker compose up -d db
  python scripts/ingest_documents.py                       # 400 words / 60 overlap
  python scripts/ingest_documents.py --chunk-size 40 --chunk-overlap 10

Re-running skips unchanged documents. Each chunking config is stored separately.
Exits 1 unless all 15 documents are in the index for the chosen config.
"""
from pathlib import Path
import argparse, sys
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv
load_dotenv(ROOT / ".env")
from app.rag.chunking import DEFAULT_OVERLAP, DEFAULT_SIZE, config_name
from app.rag.embeddings import OpenAIEmbedder
from app.rag.ingest import EXPECTED_DOCS, ingest_all
from app.rag.store import VectorStore

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chunk-size", type=int, default=DEFAULT_SIZE)
    ap.add_argument("--chunk-overlap", type=int, default=DEFAULT_OVERLAP)
    args = ap.parse_args()
    store = VectorStore()
    store.ensure_schema()
    res = ingest_all(store, OpenAIEmbedder(), config_name(args.chunk_size, args.chunk_overlap),
                     args.chunk_size, args.chunk_overlap)
    print(res)
    ok = res["documents_in_index"] == EXPECTED_DOCS
    print(f"INGEST {'PASS' if ok else 'FAIL'}: {res['documents_in_index']}/{EXPECTED_DOCS} documents indexed ({res['config']})")
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
