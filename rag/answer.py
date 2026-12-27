"""Build the prompt, then check the model's citations against the pages it was given."""

import json
import re

from rag.chunks import Chunk

CONTEXT_CHARS = 10000
NOT_FOUND = "Not found in the documents."

PROMPT = """You answer questions about {subject}, using only the sources below.

{context}

Question: {question}

Rules:
1. Use only the sources. If they do not contain the answer for the exact entity, item and date asked about, set "answer" to "{not_found}" and "citations" to [].
2. Copy numbers exactly as printed and include the unit. Check the row label and the column header before you use a number from a table.
3. Answer in one or two sentences, in the language of the question. If the question has several parts, answer every part.
4. Cite every source you used. "quote" is a short passage or table row copied exactly from that source.

Return only this JSON:
{{"answer": "...", "citations": [{{"doc_id": "...", "page_num": 1, "quote": "..."}}]}}"""


# Asked about one page at a time, when the first try found nothing.
SECOND_LOOK = PROMPT.replace("using only the sources below", "using only the page below").replace(
    "1. Use only the sources. If they do not contain the answer for the exact entity, item and date asked about, set",
    "1. Read the whole page, every sentence and every table row. The page may use other words than the question. "
    "If it does not give the answer for the entity and date asked about, set")
SECOND_LOOK_PAGES = 3


def pick_context(ranked: list[Chunk], limit: int = CONTEXT_CHARS) -> list[Chunk]:
    """The best chunks that fit. Every system gets the same number of characters."""
    picked, used = [], 0
    for chunk in ranked:
        if used + len(chunk.text) > limit:
            break
        picked.append(chunk)
        used += len(chunk.text)
    return picked


def build_prompt(question: str, context: list[Chunk], subject: str = "Indian financial documents",
                 template: str = PROMPT) -> str:
    sources = "\n\n".join(f"[{c.doc_id} | Page {c.page_num}] {c.title}\n{c.text}" for c in context)
    return template.format(subject=subject, context=sources, question=question, not_found=NOT_FOUND)


def squash(text: str) -> str:
    """Letters and digits only, so table bars, commas and spacing do not matter in a comparison."""
    return re.sub(r"[^\w.\u0900-\u097f]|_", "", str(text).lower())


def numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", re.sub(r"(?<=\d),(?=\d)", "", text)))


def parse(raw: str, repair: bool = False) -> dict:
    """Read the model's JSON. Anything unreadable becomes a refusal, never a guess.

    With repair, broken JSON is read field by field, so one stray quote mark does not lose an answer.
    """
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    try:
        data = json.loads(match.group(0) if match else raw, strict=False)
    except json.JSONDecodeError:
        data = read_fields(raw) if repair else {}
    if not isinstance(data, dict) or not isinstance(data.get("answer"), (str, int, float)):
        return {"answer": NOT_FOUND, "citations": [], "error": "unreadable model output"}
    citations = data.get("citations")
    citations = [c for c in citations if isinstance(c, dict)] if isinstance(citations, list) else []
    return {"answer": str(data["answer"]).strip(), "citations": citations}


def read_fields(raw: str) -> dict:
    def field(name: str, text: str) -> str | None:
        found = re.search(rf'"{name}"\s*:\s*"((?:[^"\\]|\\.)*)', text, re.DOTALL)
        if not found:
            return None
        try:
            return json.loads(f'"{found.group(1)}"', strict=False)
        except json.JSONDecodeError:
            return found.group(1)

    citations = []
    for part in raw.split('"doc_id"')[1:]:
        page = re.search(r'"page_num"\s*:\s*"?(\d+)', part)
        citations.append({"doc_id": field("doc_id", '"doc_id"' + part), "page_num": page and page.group(1),
                          "quote": field("quote", part)})
    return {"answer": field("answer", raw), "citations": citations}


def figures(cells: list[str]) -> set[str]:
    """Cells that are plain numbers, without dates and years."""
    plain = [cell.replace(",", "") for cell in cells if re.fullmatch(r"[-(₹\s]*\d[\d,]*(\.\d+)?[)%\s]*", cell)]
    return {number for cell in plain for number in numbers(cell) if not re.fullmatch(r"(19|20)\d\d", number)}


def table_row(quote: str, answer: str, context: list[Chunk]) -> list[tuple[Chunk, str]]:
    """The printed row behind a quote that rebuilds a table, like "Total | March 2026 | 5.1".

    Every part of the quote must be in one chunk. The row must hold a label from the quote and
    a figure from the answer, and if the quote has figures, that figure must be one of them.
    The printed row then replaces the model's wording.
    """
    parts = [part.strip() for part in quote.split("|") if squash(part)]
    labels = {squash(part) for part in parts if re.search(r"[^\W\d_]{2}", part)}
    wanted = numbers(answer) & (figures(parts) or numbers(answer))
    if len(parts) < 2:
        return []
    for chunk in context:
        if all(squash(part) in squash(chunk.text) for part in parts):
            for line in chunk.text.splitlines():
                cells = [cell.strip() for cell in line.split("|")]
                if labels & set(map(squash, cells)) and wanted & figures(cells):
                    return [(chunk, line.strip())]
    return []


def check(parsed: dict, context: list[Chunk], repair: bool = False, question: str = "") -> dict:
    """Keep only citations whose quote is really on a page the model was given.

    A right quote with the wrong page number is moved to the right page. An answer with no
    citation left becomes a refusal. With repair, table_row also counts. Numbers that the question
    already has, such as a date, need no proof.
    """
    refusal = {"answer": NOT_FOUND, "citations": [], "numbers_checked": True}
    if "error" in parsed:
        return refusal | {"refused_because": parsed["error"]}
    if squash(NOT_FOUND).strip(".") in squash(parsed["answer"]) or not parsed["answer"]:
        return refusal | {"refused_because": "model found no answer"}

    kept = []
    for citation in parsed["citations"]:
        quote = squash(citation.get("quote") or "")
        if len(quote) < 4:
            continue
        holders = [chunk for chunk in context if quote in squash(chunk.text)]
        cited = [c for c in holders if (c.doc_id, str(c.page_num)) == (citation.get("doc_id"), str(citation.get("page_num")))]
        found = [((cited or holders)[0], str(citation["quote"]))] if holders else []
        if not found and repair:
            text = str(citation["quote"])
            found = table_row(text, parsed["answer"], context)
        for source, text in found:
            entry = {"doc_id": source.doc_id, "page_num": source.page_num, "quote": text}
            if entry not in kept:
                kept.append(entry)
    if not kept:
        return refusal | {"refused_because": "no citation could be verified"}
    pages = {(entry["doc_id"], entry["page_num"]) for entry in kept}
    seen = set().union(*(numbers(c.text) for c in context if (c.doc_id, c.page_num) in pages))
    # False means a number in the answer is not printed on any cited page, so show a warning.
    return {"answer": parsed["answer"], "citations": kept, "numbers_checked": numbers(parsed["answer"]) - numbers(question) <= seen}


def answer_question(question: str, ranked: list[Chunk], generate, second_look: bool, **subject) -> dict:
    """Ask the model. generate turns a prompt into text. Returns its text and the sources it had."""
    context = pick_context(ranked)
    first = {"raw": generate(build_prompt(question, context, **subject)), "context": context}
    if not second_look or check(parse(first["raw"], True), context, True)["citations"]:
        return first
    # Long sources can hide the answer from the model, so show it the best pages one by one.
    for page in list(dict.fromkeys((chunk.doc_id, chunk.page_num) for chunk in ranked))[:SECOND_LOOK_PAGES]:
        whole = pick_context([chunk for chunk in ranked if (chunk.doc_id, chunk.page_num) == page])
        raw = generate(build_prompt(question, whole, template=SECOND_LOOK, **subject))
        if check(parse(raw, True), whole, True)["citations"]:
            return {"raw": raw, "context": whole, "first_raw": first["raw"]}
    return first
