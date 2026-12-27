"""Local search: dense vectors, BM25, or both joined with Reciprocal Rank Fusion.

Mode "rows" is hybrid search that also indexes every table row on its own. A chunk of 12 rows
blurs them together, so a question about one row can miss it. The whole chunk is still returned.
"""

import hashlib
import re
from functools import cache
from pathlib import Path

import numpy as np
from rank_bm25 import BM25Okapi

from rag.chunks import Chunk, is_separator, row_label

EMBED_MODEL = "intfloat/multilingual-e5-small"
EMBED_REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
CACHE = Path(__file__).resolve().parents[1] / "data/index"
RRF_K = 60
RRF_DEPTH = 50


@cache
def embedder():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(EMBED_MODEL, revision=EMBED_REVISION, device="cpu")


def embed(texts: list[str], prefix: str) -> np.ndarray:
    return embedder().encode([f"{prefix}: {text}" for text in texts], normalize_embeddings=True, batch_size=32)


def tokenize(text: str) -> list[str]:
    """Words and numbers. 1,40,411.77 becomes 140411.77, so comma style does not matter."""
    text = re.sub(r"(?<=\d),(?=\d)", "", text.lower())
    return re.findall(r"\d+(?:\.\d+)?|[^\W\d_][\w\u0900-\u097f]*", text)


def row_entries(chunk: Chunk) -> list[tuple[str, str]]:
    """For each table row in a chunk, the text to embed and the text for BM25."""
    lines = chunk.text.splitlines()
    first = next((n for n, line in enumerate(lines) if line.startswith("|")), len(lines))
    context = "\n".join([chunk.title, *lines[:first]])
    has_header = first + 1 < len(lines) and is_separator(lines[first + 1])
    header, rows = (lines[first], lines[first + 2:]) if has_header else ("", lines[first:])
    return [(f"{context}\n{row_label(row)}", f"{context}\n{header}\n{row}") for row in rows if row_label(row)]


class Index:
    def __init__(self, chunks: list[Chunk], mode: str):
        if mode not in ("dense", "bm25", "hybrid", "rows"):
            raise ValueError(f"unknown search mode {mode!r}")
        self.chunks, self.mode = chunks, mode
        # One entry per chunk, then one per table row that points back to its chunk.
        entries = [(number, chunk.embed_text, f"{chunk.title} {chunk.text}") for number, chunk in enumerate(chunks)]
        if mode == "rows":
            entries += [(number, *texts) for number, chunk in enumerate(chunks) for texts in row_entries(chunk)]
        self.owner = np.array([number for number, _, _ in entries])
        if mode != "bm25":
            texts = [text for _, text, _ in entries]
            key = hashlib.sha256("\0".join([EMBED_MODEL, EMBED_REVISION, *texts]).encode()).hexdigest()[:24]
            path = CACHE / f"{key}.npy"
            if path.exists():
                self.vectors = np.load(path)
            else:
                self.vectors = embed(texts, "passage")
                CACHE.mkdir(parents=True, exist_ok=True)
                np.save(path, self.vectors)
        if mode != "dense":
            self.bm25 = BM25Okapi([tokenize(text) for _, _, text in entries])

    def rankings(self, question: str) -> list[np.ndarray]:
        scores = []
        if self.mode != "bm25":
            scores.append(self.vectors @ embed([question], "query")[0])
        if self.mode != "dense":
            scores.append(self.bm25.get_scores(tokenize(question)))
        # A stable sort keeps ties in document order, so results repeat exactly.
        orders = [self.owner[np.argsort(-score, kind="stable")] for score in scores]
        # A chunk ranks as high as its best entry.
        return [np.array(list(dict.fromkeys(order.tolist()))) for order in orders]

    def search(self, question: str) -> list[Chunk]:
        """All candidate chunks, best first."""
        fused: dict[int, float] = {}
        for ranking in self.rankings(question):
            for rank, number in enumerate(ranking[:RRF_DEPTH].tolist(), 1):
                fused[number] = fused.get(number, 0.0) + 1 / (RRF_K + rank)
        return [self.chunks[number] for number in sorted(fused, key=lambda number: (-fused[number], number))]
