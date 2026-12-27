"""Run the evaluation and print every result. Needs no GPU.

    python -m eval.run_eval
    python -m eval.run_eval --root benchmarks/financebench

Search is run live. Answers were written by Patram on a GPU (eval.generate_answers) and are
read from eval/answers, then scored here. No other model judges them.
"""

import argparse
import json
import re
import sys
from pathlib import Path

from rag.answer import NOT_FOUND, check, parse, pick_context
from rag.chunks import Chunk
from rag.pages import ROOT, text_layer
from rag.systems import FULL_SYSTEM, SYSTEMS, build


def load_questions(root: Path = ROOT) -> list[dict]:
    return json.loads((root / "eval/questions.json").read_text(encoding="utf-8"))


def answers_path(system: str, root: Path = ROOT) -> Path:
    return root / "eval/answers" / f"{re.sub(r'[^a-z0-9]+', '-', system)}.json"


def normal(text: str) -> str:
    return " ".join(re.sub(r"(?<=\d),(?=\d)", "", text.lower()).split())


def contains(answer: str, expected: str) -> bool:
    """True if the expected value is in the answer as a whole number or phrase, not inside another."""
    return re.search(rf"(?<![\w.]){re.escape(normal(expected))}(?!\w|\.\d)", normal(answer)) is not None


def is_correct(question: dict, answer: str) -> bool:
    return all(any(contains(answer, option) for option in part) for part in question["answer"])


def pages_hit(question: dict, pages: set[tuple[str, int]]) -> bool:
    """True if every part of the question has at least one page that answers it."""
    return all(any((page["doc_id"], page["page_num"]) in pages for page in part) for part in question["evidence"])


def value_given(question: dict, context: list[Chunk]) -> bool:
    """True if every value the answer needs is readable in the text given from a page that has it.

    For a calculation these are its inputs, because the result itself is printed nowhere.
    """
    parts = zip(question["answer"], question["evidence"])
    if "inputs" in question:
        parts = [(options, sum(question["evidence"], [])) for options in question["inputs"]]
    return all(
        any(contains(chunk.text, option) for option in options for chunk in context
            if {"doc_id": chunk.doc_id, "page_num": chunk.page_num} in places)
        for options, places in parts)


def needs_scan(questions: list[dict], root: Path) -> set[str]:
    """IDs of the questions with at least one part whose answer is on a scanned page."""
    scans = {(row["doc_id"], row["page_num"]): row["is_scan"] for row in text_layer(root)}
    return {question["id"] for question in questions
            if any(all(scans[place["doc_id"], place["page_num"]] for place in part) for part in question["evidence"])}


def share(values: list[bool]) -> str:
    return f"{sum(values)}/{len(values)} {sum(values) / len(values):.0%}" if values else "-"


def score_search(system: str, questions: list[dict], root: Path) -> dict:
    index = build(system, root)
    found, given, ranks = {}, {}, []
    for question in questions:
        if question["type"] == "unanswerable":
            continue
        ranked = index.search(question["question"])
        context = pick_context(ranked)
        found[question["id"]] = pages_hit(question, {(c.doc_id, c.page_num) for c in context})
        given[question["id"]] = value_given(question, context)
        wanted = {(page["doc_id"], page["page_num"]) for part in question["evidence"] for page in part}
        order = list(dict.fromkeys((c.doc_id, c.page_num) for c in ranked))
        ranks.append(next((1 / rank for rank, page in enumerate(order, 1) if page in wanted), 0.0))
    return {"found": found, "given": given, "mrr": sum(ranks) / len(ranks)}


def score_answers(saved: dict, questions: list[dict], repair: bool = False) -> list[dict]:
    rows = []
    for question in questions:
        entry = saved[question["id"]]
        result = check(parse(entry["raw"], repair), [Chunk(**chunk) for chunk in entry["context"]], repair)
        refused = result["answer"] == NOT_FOUND
        row = {"id": question["id"], "type": question["type"], "refused": refused, "result": result}
        if question["type"] != "unanswerable":
            cited = {(c["doc_id"], c["page_num"]) for c in result["citations"]}
            row["correct"] = not refused and is_correct(question, result["answer"])
            row["cited"] = pages_hit(question, cited)
        rows.append(row)
    return rows


def table(title: str, header: list[str], rows: list[list[str]]) -> None:
    widths = [max(len(row[i]) for row in [header, *rows]) for i in range(len(header))]
    print(f"\n{title}")
    for row in [header, *rows]:
        print("  ".join(cell.ljust(width) for cell, width in zip(row, widths)).rstrip())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--root", type=Path, default=ROOT, help="folder with data/ and eval/, for another document set")
    root = parser.parse_args().root
    questions = load_questions(root)
    kinds = {question["id"]: question["type"] for question in questions}
    types = [kind for kind in dict.fromkeys(kinds.values()) if kind != "unanswerable"]
    scans = needs_scan(questions, root)
    search_rows, scan_rows, answer_rows, skipped, details = [], [], [], [], {}
    for system in SYSTEMS:
        try:
            search = score_search(system, questions, root)
        except FileNotFoundError as exc:
            skipped.append(f"{system}: {exc}")
            continue
        found = search["found"]
        search_rows.append([system, share(list(found.values())), share(list(search["given"].values())), f"{search['mrr']:.2f}",
                            *(share([hit for id_, hit in found.items() if kinds[id_] == kind]) for kind in types)])
        by_page = [system, *(share([hit for id_, hit in search["given"].items() if (id_ in scans) == scan])
                             for scan in (True, False)), "-", "-"]
        scan_rows.append(by_page)
        path = answers_path(system, root)
        saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        if any(question["id"] not in saved for question in questions):
            if saved:
                skipped.append(f"answers of {system}: only {len(saved)} of {len(questions)} questions done")
            continue
        rows = details[system] = score_answers(saved, questions, repair=system == FULL_SYSTEM)
        repaired = [row["correct"] and row["cited"] for row in score_answers(saved, questions, repair=True) if "correct" in row]
        asked = [row for row in rows if "correct" in row]
        by_page[3:] = [share([row["correct"] for row in asked if (row["id"] in scans) == scan]) for scan in (True, False)]
        answer_rows.append([
            system,
            share([row["correct"] for row in asked]),
            share([row["cited"] for row in asked]),
            share([row["correct"] and row["cited"] for row in asked]),
            share(repaired),
            share([row["refused"] for row in rows if row["type"] == "unanswerable"]),
            share([not row["refused"] and not row["correct"] for row in asked]),
        ])

    print(f"{len(questions)} questions")
    # "value given" is the stricter test: a scanned page can be found while its text is garbled.
    table("SEARCH: what reached the model (question types count pages)",
          ["system", "right pages given", "right value given", "MRR", *types], search_rows)
    if scans:
        table("SCANS AND DIGITAL PAGES", ["system", "value given: scans", "value given: digital",
                                          "correct: scans", "correct: digital"], scan_rows)
    if answer_rows:
        table("ANSWERS", ["system", "correct", "right page cited", "both", "both, repaired check", "refused when it should", "wrong answer given"],
              answer_rows)
        (root / "eval/results.json").write_text(json.dumps(details, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\nEvery answer is in {root / 'eval/results.json'}")
    else:
        print("\nNo answers yet. On a GPU, run: python -m eval.generate_answers")
    for line in skipped:
        print(f"skipped {line}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
