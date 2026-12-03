"""Word-window chunking with character offsets.

Sizes are counted in words (whitespace tokens), not model tokens. One word is
roughly 1.3 model tokens, so the 400/60 default is about 520/80 tokens. No
tokenizer download is needed, which keeps the pipeline offline-testable.
"""
from dataclasses import dataclass
import re

WORD = re.compile(r"\S+")
DEFAULT_SIZE = 400
DEFAULT_OVERLAP = 60

@dataclass(frozen=True)
class Chunk:
    index: int
    text: str
    char_start: int
    char_end: int
    word_count: int

def config_name(size: int = DEFAULT_SIZE, overlap: int = DEFAULT_OVERLAP) -> str:
    return f"w{size}o{overlap}"

def chunk_text(text: str, size: int = DEFAULT_SIZE, overlap: int = DEFAULT_OVERLAP) -> list[Chunk]:
    if size < 1 or not 0 <= overlap < size:
        raise ValueError("need size >= 1 and 0 <= overlap < size")
    words = [(m.start(), m.end()) for m in WORD.finditer(text)]
    if not words:
        return []
    step = size - overlap
    chunks: list[Chunk] = []
    start = 0
    while True:
        window = words[start:start + size]
        cs, ce = window[0][0], window[-1][1]
        chunks.append(Chunk(len(chunks), text[cs:ce], cs, ce, len(window)))
        if start + size >= len(words):
            break
        start += step
    return chunks
