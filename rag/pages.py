"""Load page text, either as read by Patram or as extracted by PyMuPDF."""

import json
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Page:
    doc_id: str
    title: str
    page_num: int
    text: str


def text_layer(root: Path = ROOT) -> list[dict]:
    """Every page in the manifest, with the PDF's own text and whether the page is a scan."""
    lines = (root / "data/text_layer.jsonl").read_text(encoding="utf-8").split("\n")
    return [json.loads(line) for line in lines if line]


def load_pages(source: str, root: Path = ROOT) -> list[Page]:
    """Load every page. source is "pymupdf" or a run in data/extracted."""
    titles = {doc["doc_id"]: doc["title"] for doc in json.loads((root / "data/manifest.json").read_text(encoding="utf-8"))}
    pages, missing = [], []
    for row in text_layer(root):
        doc_id, number, text = row["doc_id"], row["page_num"], row["text"]
        if source != "pymupdf":
            path = root / "data/extracted" / source / doc_id / f"p{number:04d}.json"
            record = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"status": "error"}
            if record["status"] == "error":
                missing.append(f"{doc_id} p{number}")
                continue
            text = "" if record["status"] == "blank" else record["markdown_text"]
        pages.append(Page(doc_id, titles[doc_id], number, text))
    if missing:
        # A partial run would make the comparison between systems unfair.
        raise FileNotFoundError(f"run {source!r} has no text for {len(missing)} pages, first: {missing[0]}")
    return pages
