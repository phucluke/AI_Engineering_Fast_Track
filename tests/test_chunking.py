"""Chunking tests. No network, no DB."""
import json
from pathlib import Path
import pytest
from app.rag.chunking import chunk_text, config_name

ROOT = Path(__file__).resolve().parents[1]

def test_offsets_point_back_into_source():
    text = "alpha beta gamma\n\ndelta epsilon zeta eta theta iota kappa lambda mu nu"
    for c in chunk_text(text, size=4, overlap=1):
        assert text[c.char_start:c.char_end] == c.text

def test_window_and_overlap():
    words = "w0 w1 w2 w3 w4 w5 w6 w7 w8 w9".split()
    chunks = chunk_text(" ".join(words), size=4, overlap=1)
    assert [c.text.split()[0] for c in chunks] == ["w0", "w3", "w6"]  # step = size - overlap = 3
    assert all(c.word_count == 4 for c in chunks)
    assert chunks[-1].text.split()[-1] == "w9"  # last word is covered
    assert chunks[0].text.split()[-1] == chunks[1].text.split()[0] == "w3"  # overlap = 1 word

def test_short_text_is_one_chunk_and_empty_is_none():
    assert len(chunk_text("one short note", size=400, overlap=60)) == 1
    assert chunk_text("   \n\t ", size=400, overlap=60) == []

def test_invalid_parameters_rejected():
    with pytest.raises(ValueError):
        chunk_text("a b c", size=0, overlap=0)
    with pytest.raises(ValueError):
        chunk_text("a b c", size=4, overlap=4)

def test_config_name():
    assert config_name(400, 60) == "w400o60"

def test_manifest_documents_fit_in_default_chunk():
    # The shipped fixtures are ~70 words each, so default 400/60 gives one chunk per document.
    manifest = json.loads((ROOT / "data/documents/manifest.json").read_text(encoding="utf-8"))
    for doc in manifest:
        text = (ROOT / doc["path"]).read_text(encoding="utf-8")
        assert len(chunk_text(text)) == 1, doc["doc_id"]
