import json

import numpy as np
import pytest

from eval.run_eval import contains, is_correct, load_questions, pages_hit, value_given
from ingest.render_pages import parse_pages
from rag.answer import NOT_FOUND, answer_question, build_prompt, check, parse, pick_context
from rag.chunks import TABLE_ROWS, Chunk, make_chunks
from rag.pages import ROOT, Page
from rag.search import Index, tokenize

FINANCEBENCH = ROOT / "benchmarks/financebench"
HEADER = "| Particulars | FY26 | FY25 |\n|---|---|---|"


def page(text, number=1):
    return Page("doc", "Annual results", number, text)


def chunk(text, number=1, doc="doc"):
    return Chunk(doc, "Title", number, text, text)


def test_table_chunks_repeat_header_title_and_units():
    rows = "\n".join(f"| Item {letter * 3} | {n}.5 | {n} |" for n, letter in enumerate("abcdefghijklmnopqrst"))
    text = f"# Results\n\nIntro sentence.\n\nBalance sheet\n(₹ in crore)\n\n{HEADER}\n{rows}\n\nFootnote."
    chunks = make_chunks([page(text)], "table")
    tables = [c for c in chunks if "|---" in c.text]
    assert len(tables) == 2
    assert all("(₹ in crore)" in c.text and HEADER in c.text and c.text.startswith("Results") for c in tables)
    assert sum(c.text.count("| Item") for c in tables) == 20
    assert max(c.text.count("| Item") for c in tables) == TABLE_ROWS
    assert "Item aaa" in tables[0].embed_text and "0.5" not in tables[0].embed_text
    assert any("Footnote." in c.text for c in chunks)


def test_long_tables_carry_their_section_name():
    rows = "\n".join(["| Segment Assets | | |"] + [f"| Part {letter * 3} | 1 | 2 |" for letter in "abcdefghijklmno"])
    second = make_chunks([page(f"{HEADER}\n{rows}")], "table")[1]
    assert "Section: Segment Assets" in second.text


@pytest.mark.parametrize("chunker", ["naive", "table"])
def test_chunks_lose_no_words_and_stay_on_their_page(chunker):
    text = "\n\n".join(f"Paragraph {n}. " + f"word{n} " * 90 for n in range(12))
    chunks = make_chunks([page(text, 3), page("", 4), page("Last page", 5)], chunker)
    assert set(text.split()) <= set(" ".join(c.text for c in chunks if c.page_num == 3).split())
    assert {c.page_num for c in chunks} == {3, 5}


def test_bm25_ignores_comma_style():
    assert tokenize("₹1,40,411.77 Crore") == ["140411.77", "crore"]
    index = Index([chunk("Deposits 59,75,642.12"), chunk("Total 1,40,411.77", 2), chunk("Other", 3)], "bm25")
    assert index.search("140411.77")[0].page_num == 2


def test_context_stops_at_the_limit():
    assert len(pick_context([chunk("x" * 400)] * 5, limit=1000)) == 2


def reply(answer, *citations):
    return json.dumps({"answer": answer, "citations": [dict(zip(("doc_id", "page_num", "quote"), c)) for c in citations]})


def test_check_keeps_real_quotes_and_corrects_the_page():
    context = [chunk("| Total income | 1,40,411.77 |", 2), chunk("Dividend of ₹17.35 per share", 12)]
    result = check(parse("```json\n" + reply("₹1,40,411.77 crore", ("doc", 2, "Total income 1,40,411.77")) + "\n```"), context)
    assert result["citations"][0]["page_num"] == 2 and result["numbers_checked"]
    moved = check(parse(reply("₹17.35", ("doc", 2, "Dividend of ₹17.35"))), context)
    assert moved["citations"][0]["page_num"] == 12
    wrong_number = check(parse(reply("₹18.35", ("doc", 12, "Dividend of"))), context)
    assert wrong_number["numbers_checked"] is False


@pytest.mark.parametrize("raw", [
    "no json here", '{"answer": ', reply(NOT_FOUND), reply("not found in the documents"),
    reply("₹99", ("doc", 2, "an invented quote")), reply("₹99"), '{"answer": "x", "citations": "bad"}',
])
def test_check_refuses_without_a_verified_citation(raw):
    result = check(parse(raw), [chunk("Total income 5", 2)])
    assert result["answer"] == NOT_FOUND and result["citations"] == [] and result["refused_because"]


def test_answer_matching():
    assert contains("It was ₹1,40,411.77 crore.", "140411.77")
    assert not contains("₹1,40,411.77", "411.77") and not contains("18.5 IPOs", "18")
    question = {"answer": [["18"], ["17"]], "evidence": [[{"doc_id": "a", "page_num": 1}], [{"doc_id": "b", "page_num": 2}]]}
    assert is_correct(question, "18 in January and 17 in February") and not is_correct(question, "18 in January")
    assert pages_hit(question, {("a", 1), ("b", 2)}) and not pages_hit(question, {("a", 1)})


@pytest.mark.parametrize("root", [ROOT, FINANCEBENCH])
def test_questions_are_well_formed(root):
    manifest = {doc["doc_id"]: doc for doc in json.loads((root / "data/manifest.json").read_text(encoding="utf-8"))}
    questions = load_questions(root)
    assert len({question["id"] for question in questions}) == len(questions)
    for question in questions:
        assert len(question["answer"]) == len(question["evidence"])
        assert (question["type"] == "unanswerable") == (not question["answer"])
        for part in question["evidence"]:
            for place in part:
                pages = manifest[place["doc_id"]].get("pages")
                assert pages is None or place["page_num"] in parse_pages(pages, 10**6)


def test_prompt_survives_braces_and_tags_every_source():
    prompt = build_prompt("What {is} this?", [chunk("a {b} c", 7)])
    assert "[doc | Page 7] Title\na {b} c" in prompt and "What {is} this?" in prompt


def test_a_garbled_page_does_not_count_as_value_given():
    question = {"answer": [["65723.78"]], "evidence": [[{"doc_id": "doc", "page_num": 2}]]}
    assert value_given(question, [chunk("Employee cost 65,723.78", 2)])
    assert not value_given(question, [chunk("Employee cost 65.72 3.78", 2)])
    assert not value_given(question, [chunk("Unrelated 65,723.78", 9)])


def test_a_calculation_needs_every_input():
    question = {"answer": [["1.73"]], "inputs": [["1001425"], ["577464"]], "evidence": [[{"doc_id": "doc", "page_num": 2}]]}
    assert value_given(question, [chunk("Current assets 1,001,425", 2), chunk("Current liabilities 577,464", 2)])
    assert not value_given(question, [chunk("Current assets 1,001,425", 2)])


@pytest.mark.parametrize("answer, right", [
    ("Block generated $382 million.", True), ("$381.6 million", True), ("$381,603 thousand", True),
    ("$381,603 million", False), ("$465,699 thousand", False)])
def test_financebench_answers_need_the_right_unit(answer, right):
    question = next(q for q in load_questions(FINANCEBENCH) if q["id"] == "FB07661")
    assert is_correct(question, answer) == right


SHEET = "Balance sheet\n| Item | 31.03.2026 | 31.03.2025 |\n|---|---|---|\n| a | Deposits | 59.5 | 53.8 |\n| | Total | 1,405.7 | 1,201.2 |"


@pytest.mark.parametrize("quote, answer, row", [
    ("Total | 31.03.2026 | 1,405.7", "₹1,405.7 crore", "| | Total | 1,405.7 | 1,201.2 |"),
    ("| a | Deposits | 59.5 | | | Total | 1,405.7 |", "₹1,405.7 crore", "| | Total | 1,405.7 | 1,201.2 |"),
    ("Total | 31.03.2026 | 59.5", "₹59.5 crore", None),        # the value of another row
    ("Total | 31.03.2026 | 9,999.9", "₹9,999.9 crore", None),  # an invented value
    ("Total | 31.03.2026", "On 31 March 2026", None),          # only a date in common
])
def test_a_rebuilt_table_row_counts_only_if_it_is_printed(quote, answer, row):
    parsed = parse(reply(answer, ("doc", 1, quote)))
    assert check(parsed, [chunk(SHEET)])["citations"] == []
    assert [c["quote"] for c in check(parsed, [chunk(SHEET)], repair=True)["citations"]] == ([row] if row else [])


@pytest.mark.parametrize("broken", [
    reply("₹59.5", ("doc", 1, "Deposits | 59.5"))[:-2] + '"]}', reply("₹59.5", ("doc", 1, "Deposits | 59.5"))[:-4]])
def test_broken_json_is_read_only_with_repair(broken):
    assert check(parse(broken), [chunk(SHEET)])["answer"] == NOT_FOUND
    assert check(parse(broken, True), [chunk(SHEET)], True)["answer"] == "₹59.5"


def test_second_look_goes_page_by_page_only_after_a_refusal():
    ranked, prompts = [chunk("Alpha 1", 1), chunk("Beta 2", 2), chunk("More of page one", 1)], []

    def generate(prompt):
        prompts.append(prompt)
        whole = "page below" in prompt
        return reply("2", ("doc", 2, "Beta 2")) if whole and "Beta 2" in prompt else reply(NOT_FOUND)

    result = answer_question("Beta?", ranked, generate, second_look=True)
    assert [c.page_num for c in result["context"]] == [2] and len(prompts) == 3
    assert "More of page one" in prompts[1] and "Beta" not in prompts[1].split("Question:")[0]
    prompts.clear()
    answer_question("Beta?", ranked, generate, second_look=False)
    assert len(prompts) == 1
    prompts.clear()
    answer_question("Alpha?", ranked, lambda p: prompts.append(p) or reply("1", ("doc", 1, "Alpha 1")), second_look=True)
    assert len(prompts) == 1


def test_row_index_finds_one_row_and_returns_its_whole_chunk(monkeypatch, tmp_path):
    monkeypatch.setattr("rag.search.embed", lambda texts, prefix: np.array(
        [[float("Employee cost" in text and "Deposits" not in text), 1.0] for text in texts]))
    monkeypatch.setattr("rag.search.CACHE", tmp_path)
    table = f"{HEADER}\n| Deposits | 1 | 2 |\n| Employee cost | 3 | 4 |"
    chunks = [chunk("Other text about cost", 1), chunk(table, 2), chunk("More text", 3)]
    found = Index(chunks, "rows").search("Employee cost")
    assert found[0] == chunks[1] and sorted(c.page_num for c in found) == [1, 2, 3]
