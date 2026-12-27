"""Find where a quote is printed on a PDF page, so the page image can show it highlighted."""

import re
from difflib import SequenceMatcher
from statistics import median

import pymupdf

# Share of the quote's words that must be found together on the page.
MIN_MATCH = 0.8
# For scans: how alike a printed row and the quote must be, and how much better than the next row.
MIN_LIKENESS = 0.7
MIN_LEAD = 0.1


def split_words(text: str) -> list[str]:
    text = re.sub(r"(?<=\d),(?=\d)", "", text.lower())
    return re.findall(r"\d+(?:\.\d+)?|[^\W\d_]+", text)


def page_words(page: pymupdf.Page) -> list[tuple[str, pymupdf.Rect]]:
    """The words of the page with their places, in the order the PDF stores them."""
    return [(word, pymupdf.Rect(item[:4]) * page.rotation_matrix)
            for item in page.get_text("words") for word in split_words(item[4])]


def in_order(quote: list[str], printed: list[tuple[str, pymupdf.Rect]]) -> list[pymupdf.Rect]:
    """Sentences, also over several lines or in one column of two."""
    size, best, start = len(quote), 0, 0
    for first in range(len(printed) - size + 1):
        score = sum(word == printed[first + n][0] for n, word in enumerate(quote))
        if score > best:
            best, start = score, first
    return [box for _, box in printed[start:start + size]] if best >= MIN_MATCH * size else []


def in_a_row(quote: list[str], printed: list[tuple[str, pymupdf.Rect]]) -> list[pymupdf.Rect]:
    """Table rows, whose cells a PDF can store in any order."""
    best: dict[str, pymupdf.Rect] = {}
    for _, anchor in printed:
        middle = (anchor.y0 + anchor.y1) / 2
        row = {word: box for word, box in printed if box.y0 < middle < box.y1 and word in quote}
        if len(row) > len(best):
            best = row
    return list(best.values()) if len(best) >= MIN_MATCH * len(set(quote)) else []


def like_a_row(quote: str, page: pymupdf.Page) -> list[pymupdf.Rect]:
    """Table rows on scans, whose hidden text often has the right characters but wrong spaces."""
    def characters(text: str) -> str:
        return re.sub(r"[\W_]", "", text.lower())

    items = sorted(((pymupdf.Rect(item[:4]) * page.rotation_matrix, item[4]) for item in page.get_text("words")),
                   key=lambda item: item[0].y0 + item[0].y1)
    wanted = characters(quote)
    if not items or len(wanted) < 12:
        return []
    height = median(box.height for box, _ in items)
    items = [(box, text) for box, text in items if box.height < 2 * height]  # drops stamps and signatures
    reach = height / 2
    rows: list[list[tuple[pymupdf.Rect, str]]] = []
    for box, text in items:
        middle = (box.y0 + box.y1) / 2
        first = rows[-1][0][0] if rows else None
        if first and abs(middle - (first.y0 + first.y1) / 2) < reach:
            rows[-1].append((box, text))
        else:
            rows.append([(box, text)])
    scores = []
    for row in rows:
        printed = characters("".join(text for _, text in sorted(row, key=lambda item: item[0].x0)))
        scores.append(SequenceMatcher(None, wanted, printed, autojunk=False).ratio())
    best, second = sorted([*scores, 0.0], reverse=True)[:2]
    if best < MIN_LIKENESS or best - second < MIN_LEAD:
        return []
    return [box for box, _ in rows[scores.index(best)]]


def join_lines(boxes: list[pymupdf.Rect]) -> list[pymupdf.Rect]:
    lines: list[pymupdf.Rect] = []
    for box in boxes:
        if lines and lines[-1].y0 < (box.y0 + box.y1) / 2 < lines[-1].y1:
            lines[-1].include_rect(box)
        else:
            lines.append(pymupdf.Rect(box))
    return lines


def find_quote(page: pymupdf.Page, quote: str) -> list[dict]:
    """Boxes around the quoted lines, as shares of the page size. Empty if unsure.

    Some scans have no hidden text, or only noise. Their quotes get no box.
    """
    printed = page_words(page)
    whole = split_words(quote)
    if not whole:
        return []
    boxes = in_order(whole, printed)
    if not boxes:  # maybe several table rows
        for part in filter(None, map(split_words, quote.splitlines())):
            boxes += in_order(part, printed) or in_a_row(part, printed)
    if not boxes:
        for line in quote.splitlines():
            boxes += like_a_row(line, page)
    return shares(join_lines(boxes), page)


def find_figures(page: pymupdf.Page, figures: set[str], lines: list[dict]) -> list[dict]:
    """Boxes around these numbers, but only inside the lines that find_quote returned."""
    width, height = page.rect.width, page.rect.height

    def inside(box: pymupdf.Rect) -> bool:
        x, y = (box.x0 + box.x1) / 2 / width, (box.y0 + box.y1) / 2 / height
        return any(line["x"] <= x <= line["x"] + line["w"] and line["y"] <= y <= line["y"] + line["h"] for line in lines)

    return shares([box for word, box in page_words(page) if word in figures and inside(box)], page)


def shares(boxes: list[pymupdf.Rect], page: pymupdf.Page) -> list[dict]:
    width, height = page.rect.width, page.rect.height
    return [{"x": box.x0 / width, "y": box.y0 / height, "w": box.width / width, "h": box.height / height} for box in boxes]
