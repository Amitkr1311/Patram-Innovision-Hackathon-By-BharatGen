"""Split pages into chunks. A chunk never crosses a page, so its citation is always exact."""

import re
from dataclasses import dataclass

from rag.pages import Page

CHUNK_CHARS = 1200
OVERLAP_CHARS = 200
TABLE_ROWS = 12
TABLE_CHARS = 2500


@dataclass(frozen=True)
class Chunk:
    doc_id: str
    title: str
    page_num: int
    text: str        # shown to the generator
    embed_text: str  # turned into a vector


def naive_chunks(page: Page) -> list[Chunk]:
    """Fixed windows of characters, the usual baseline."""
    text = page.text.strip()
    starts = range(0, max(len(text) - OVERLAP_CHARS, 1), CHUNK_CHARS - OVERLAP_CHARS) if text else []
    windows = [text[start:start + CHUNK_CHARS] for start in starts]
    return [Chunk(page.doc_id, page.title, page.page_num, window, window) for window in windows]


def cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def is_separator(line: str) -> bool:
    return re.fullmatch(r"[\s|:-]+", line) is not None and "-" in line


def blocks(text: str) -> list[list[str]]:
    """Group lines into headings, tables and paragraphs."""
    groups: list[list[str]] = []
    kind = None
    for line in text.splitlines():
        line = line.strip()
        new = ("blank" if not line else "table" if line.startswith("|")
               else "heading" if line.startswith("#") else "text")
        if new != "blank":
            if new == kind and new != "heading":
                groups[-1].append(line)
            else:
                groups.append([line])
        kind = new
    return groups


def table_chunks(page: Page) -> list[Chunk]:
    """Keep table rows together with their title, units and column headers."""
    chunks: list[Chunk] = []
    headings: dict[int, str] = {}
    prose: list[str] = []

    def add(body: str, embed: str) -> None:
        path = " > ".join(headings[level] for level in sorted(headings))
        prefix = f"{path}\n" if path else ""
        chunks.append(Chunk(page.doc_id, page.title, page.page_num, prefix + body,
                            f"{page.title}\n{prefix}{embed}"))

    def flush() -> None:
        if prose:
            body = "\n".join(prose)
            add(body, body)
            prose.clear()

    groups = blocks(page.text)
    for number, lines in enumerate(groups):
        if lines[0].startswith("#"):
            flush()
            level = len(lines[0]) - len(lines[0].lstrip("#"))
            headings = {key: value for key, value in headings.items() if key < level}
            headings[level] = lines[0].lstrip("# ")
        elif lines[0].startswith("|"):
            # The short lines just above a table are its title and units.
            caption = []
            for before in reversed(groups[max(number - 2, 0):number]):
                if before[0].startswith(("#", "|")) or len(" ".join(before)) > 200:
                    break
                caption.insert(0, " ".join(before))
            flush()
            has_header = len(lines) > 1 and is_separator(lines[1])
            header = lines[:2] if has_header else []
            rows = [line for line in lines[len(header):] if not is_separator(line)]
            size = sum(map(len, header))
            part: list[str] = []
            section = ""
            for index, row in enumerate(rows):
                part.append(row)
                following = rows[index + 1] if index + 1 < len(rows) else None
                if following is None or len(part) >= TABLE_ROWS or size + sum(map(len, part)) + len(following) > TABLE_CHARS:
                    labels = "; ".join(filter(None, (row_label(line) for line in part)))
                    context = "\n".join(caption + ([f"Section: {section}"] if section else []))
                    # Digits carry no meaning for an embedding and would push the labels out of
                    # its input limit. BM25 still sees them, because it indexes the full text.
                    names = " | ".join(dict.fromkeys(cells(header[0]))) if header else ""
                    add("\n".join(filter(None, [context, *header, *part])), f"{context}\n{labels}\n{names}")
                    # A row without values names the section that the next rows belong to.
                    section = next((row_label(line) for line in reversed(part) if not has_values(line)), section)
                    part = []
        else:
            text = " ".join(lines) if len(lines) == 1 else "\n".join(lines)
            for piece in split_long(text):
                if prose and sum(map(len, prose)) + len(piece) > CHUNK_CHARS:
                    flush()
                prose.append(piece)
    flush()
    return chunks


def split_long(text: str) -> list[str]:
    """Split a long paragraph at sentence or line ends."""
    pieces = [""]
    for sentence in re.split(r"(?<=[.;:])\s+|\n", text):
        if pieces[-1] and len(pieces[-1]) + len(sentence) > CHUNK_CHARS:
            pieces.append("")
        pieces[-1] = f"{pieces[-1]} {sentence}".strip()
    return pieces


def row_label(line: str) -> str:
    return " ".join(cell for cell in cells(line) if re.search(r"[^\W\d_]{2}", cell))


def has_values(line: str) -> bool:
    return any(re.search(r"\d", cell) and not re.search(r"[^\W\d_]{2}", cell) for cell in cells(line)[1:])


CHUNKERS = {"naive": naive_chunks, "table": table_chunks}


def make_chunks(pages: list[Page], chunker: str) -> list[Chunk]:
    return [chunk for page in pages for chunk in CHUNKERS[chunker](page)]
