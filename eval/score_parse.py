"""Score table reading against eval/parse_labels.json. Needs no GPU.

    python -m eval.score_parse                 # every run in data/extracted

A cell counts as correct only if the right number is in the right row and column.
Shaded, empty and "-" cells must stay empty.
"""

import argparse
import json
import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NUMBER = re.compile(r"[-(]?\s*[\d,]*\.?\d+\s*\)?")


class HTMLRows(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.in_cell = [], False

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.rows.append([])
        elif tag in ("td", "th") and self.rows:
            # Repeat a merged cell so the columns after it keep their position.
            span = dict(attrs).get("colspan") or "1"
            self.rows[-1] += [""] * (int(span) if span.isdigit() else 1)
            self.in_cell = True

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            self.in_cell = False

    def handle_data(self, data):
        if self.in_cell:
            self.rows[-1][-1] += data


def table_rows(text: str) -> list[list[str]]:
    rows = [[cell.strip() for cell in line.strip().strip("|").split("|")]
            for line in text.splitlines()
            if line.strip().startswith("|") and not re.fullmatch(r"[\s|:-]+", line)]
    parser = HTMLRows()
    parser.feed(text)
    return rows + [[cell.strip() for cell in row] for row in parser.rows]


def to_number(cell: str) -> float | None:
    cell = re.sub(r"[*₹\s]", "", cell)
    if not NUMBER.fullmatch(cell):
        return None
    value = float(re.sub(r"[-(),]", "", cell))
    return -value if cell[0] in "-(" else value


def letters(text: str) -> str:
    return re.sub(r"[^a-z]", "", text.lower())


def split_row(row: list[str]) -> tuple[str, list[str]]:
    """Split a row into its label and the value cells after the last cell with words in it."""
    last = max((i for i, cell in enumerate(row) if len(letters(cell)) > 3), default=-1)
    return letters("".join(row[: last + 1])), row[last + 1:]


def score_page(text: str, labels: list[dict]) -> dict:
    rows = [split_row(row) for row in table_rows(text)]
    right = numbers_right = numbers = total = position = 0
    for label in labels:
        wanted = letters(label["label"])
        found = next((i for i in range(position, len(rows)) if wanted in rows[i][0]), None)
        cells = rows[found][1] if found is not None else []
        if found is not None:
            position = found + 1
        for column, expected in enumerate(label["values"]):
            cell = cells[column] if column < len(cells) else ""
            correct = found is not None and to_number(cell) == expected
            total += 1
            right += correct
            if expected is not None:
                numbers += 1
                numbers_right += correct
    return {"cells": total, "right": right, "numbers": numbers, "numbers_right": numbers_right}


def main(root: Path, runs: list[str]) -> None:
    pages = json.loads((root / "eval/parse_labels.json").read_text(encoding="utf-8"))
    extracted = root / "data/extracted"
    runs = runs or sorted(path.name for path in extracted.iterdir() if path.is_dir())
    print(f"{'run':<24}{'page':>6}{'numbers right':>18}{'all cells right':>18}")
    for run in runs:
        totals = {"cells": 0, "right": 0, "numbers": 0, "numbers_right": 0}
        for page in pages:
            path = extracted / run / page["doc_id"] / f"p{page['page_num']:04d}.json"
            text = json.loads(path.read_text(encoding="utf-8"))["markdown_text"] if path.exists() else ""
            score = score_page(text, page["rows"])
            totals = {key: totals[key] + score[key] for key in totals}
            print_row(run, str(page["page_num"]) if path.exists() else "none", score)
        print_row(run, "all", totals)


def print_row(run: str, page: str, score: dict) -> None:
    numbers = f"{score['numbers_right']}/{score['numbers']} {score['numbers_right'] / score['numbers']:.0%}"
    cells = f"{score['right']}/{score['cells']} {score['right'] / score['cells']:.0%}"
    print(f"{run:<24}{page:>6}{numbers:>18}{cells:>18}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("runs", nargs="*", help="run folders in data/extracted, default all")
    main(ROOT, parser.parse_args().runs)
