"""Download the PDFs in data/manifest.json to data/pdfs and check their checksums.

    python -m ingest.download_pdfs

rbi.org.in only serves PDFs to a browser. For those the script prints the link and the
file name to save it as. Run it again afterwards to check them. A file with no checksum
in the manifest gets one, so everyone who runs this later is held to the same file.
"""

import argparse
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]


def fetch(root: Path, doc: dict) -> str | None:
    """Get and check one PDF. Returns a problem, or None if the file is good."""
    path = root / "data/pdfs" / doc["file"]
    if not path.exists():
        if doc.get("browser_only"):
            return f"open in your browser and save as data/pdfs/{doc['file']}\n    {doc['source_url']}"
        try:
            response = requests.get(doc["source_url"], headers={"User-Agent": "Mozilla/5.0"}, timeout=60)
            response.raise_for_status()
        except requests.RequestException as exc:
            return f"download failed: {exc}"
        if not response.content.startswith(b"%PDF"):
            return "the site did not return a PDF"
        path.write_bytes(response.content)

    data = path.read_bytes()
    if not data.startswith(b"%PDF"):
        return f"data/pdfs/{doc['file']} is not a PDF, delete it and save it again"
    checksum = hashlib.sha256(data).hexdigest()
    if doc.setdefault("sha256", checksum) != checksum:
        return "checksum differs from the manifest: the publisher changed the file"
    return None


def download(root: Path) -> int:
    manifest_path = root / "data/manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    (root / "data/pdfs").mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        problems = list(pool.map(lambda doc: fetch(root, doc), manifest))
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    for doc, problem in zip(manifest, problems):
        print(f"{'TODO' if problem else 'ok  '} {doc['doc_id']}{': ' + problem if problem else ''}")
    missing = sum(problem is not None for problem in problems)
    print(f"{len(manifest) - missing} of {len(manifest)} PDFs ready")
    return 1 if missing else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--root", type=Path, default=ROOT, help="folder with data/ and eval/, for another document set")
    sys.exit(download(parser.parse_args().root))
