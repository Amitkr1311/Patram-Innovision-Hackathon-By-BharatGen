"""The systems that the evaluation compares. Each row changes one thing from an earlier row."""

from functools import cache
from pathlib import Path

from rag.chunks import make_chunks
from rag.pages import ROOT, load_pages
from rag.search import Index

# name: (page text, chunking, search)
SYSTEMS = {
    "1 pymupdf": ("pymupdf", "naive", "dense"),
    "2 pymupdf+hybrid": ("pymupdf", "naive", "hybrid"),
    "3 patram": ("md_v1", "naive", "dense"),
    "4 patram+halves": ("final", "naive", "dense"),
    "5 +table chunks": ("final", "table", "dense"),
    "6 +hybrid": ("final", "table", "hybrid"),
    # Designed after reading the mistakes of systems 1 to 6 on eval/questions.json. It also
    # indexes single table rows, asks again page by page after a refusal, and uses the repaired check.
    "7 improved": ("final", "table", "rows"),
}
FULL_SYSTEM = "7 improved"


@cache
def build(name: str, root: Path = ROOT) -> Index:
    source, chunker, mode = SYSTEMS[name]
    return Index(make_chunks(load_pages(source, root), chunker), mode)
