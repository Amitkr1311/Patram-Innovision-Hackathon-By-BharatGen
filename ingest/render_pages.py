"""Render the PDFs in data/manifest.json to PNGs and write data/pages/index.jsonl.

Also saves the text that each PDF holds itself to data/text_layer.jsonl. That file is committed,
so the evaluation runs without the PDFs.

    python -m ingest.render_pages --dpi 200
"""

import argparse
import hashlib
import json
import re
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
DOC_ID = re.compile(r"[a-z0-9][a-z0-9-]*")


def parse_pages(spec: str | None, page_count: int) -> list[int]:
    """Turn "1-12,40" into 1-based page numbers. None means every page."""
    if not spec:
        return list(range(1, page_count + 1))
    pages = set()
    for part in spec.split(","):
        first, _, last = part.strip().partition("-")
        start, end = int(first), int(last or first)
        if not 1 <= start <= end <= page_count:
            raise ValueError(f"page range {part.strip()!r} does not fit a {page_count}-page PDF")
        pages.update(range(start, end + 1))
    return sorted(pages)


def is_scan(page: pymupdf.Page) -> bool:
    """True if one image covers most of the page.

    Text length cannot tell: many scanned filings carry a hidden, badly OCRed text layer.
    """
    covered = max((abs(pymupdf.Rect(image["bbox"]) & page.rect) for image in page.get_image_info()), default=0)
    return covered > 0.8 * abs(page.rect)


def render(root: Path, dpi: int, skip_missing: bool = False) -> list[dict]:
    manifest = json.loads((root / "data/manifest.json").read_text(encoding="utf-8"))
    ids = [doc["doc_id"] for doc in manifest]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate doc_id in data/manifest.json")

    rows, texts = [], []
    for doc in manifest:
        doc_id = doc["doc_id"]
        if not DOC_ID.fullmatch(doc_id):
            raise ValueError(f"doc_id {doc_id!r} must use lowercase letters, digits and hyphens")
        pdf_path = root / "data/pdfs" / doc["file"]
        if not pdf_path.exists():
            if not skip_missing:
                raise FileNotFoundError(f"{pdf_path} is missing. Run: python -m ingest.download_pdfs")
            print(f"{doc_id}: SKIPPED, no PDF")
            continue
        out_dir = root / "data/pages" / doc_id
        out_dir.mkdir(parents=True, exist_ok=True)
        with pymupdf.open(pdf_path) as pdf:
            pages = parse_pages(doc.get("pages"), pdf.page_count)
            for page_num in pages:
                page = pdf[page_num - 1]
                pixmap = page.get_pixmap(dpi=dpi, alpha=False)
                png = pixmap.tobytes("png")
                path = out_dir / f"p{page_num:04d}.png"
                path.write_bytes(png)
                texts.append({"doc_id": doc_id, "page_num": page_num, "is_scan": is_scan(page), "text": page.get_text()})
                rows.append({
                    "doc_id": doc_id,
                    "page_num": page_num,
                    "image_path": path.relative_to(root).as_posix(),
                    "image_sha256": hashlib.sha256(png).hexdigest(),
                    "width": pixmap.width,
                    "height": pixmap.height,
                    "dpi": dpi,
                    "is_scan": is_scan(page),
                    "text_layer_chars": len(page.get_text().strip()),
                })
        print(f"{doc_id}: {len(pages)} pages")

    index = root / "data/pages/index.jsonl"
    index.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    (root / "data/text_layer.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in texts), encoding="utf-8", newline="\n")
    scanned = sum(row["is_scan"] for row in rows)
    documents = len({row["doc_id"] for row in rows})
    print(f"{len(rows)} pages from {documents} documents, {scanned} of them scans")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--dpi", type=int, default=200)
    parser.add_argument("--skip-missing", action="store_true", help="render only the PDFs already downloaded")
    parser.add_argument("--root", type=Path, default=ROOT, help="folder with data/ and eval/, for another document set")
    args = parser.parse_args()
    render(args.root, args.dpi, args.skip_missing)
