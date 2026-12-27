import json
import types

import numpy as np
import pymupdf
import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from ingest.render_pages import render
from rag.locate import find_quote


class FakeBackend:
    def __init__(self, text):
        self.text = text

    def generate(self, image, prompt, max_new_tokens):
        assert image is None and "Total deposits" in prompt
        return types.SimpleNamespace(text=self.text)


@pytest.fixture
def root(tmp_path, monkeypatch):
    # Keyword search is enough here, and it needs no model download.
    monkeypatch.setattr("rag.search.embed", lambda texts, prefix: np.ones((len(texts), 1)))
    monkeypatch.setattr("rag.search.CACHE", tmp_path / "index")
    (tmp_path / "data/pdfs").mkdir(parents=True)
    (tmp_path / "eval").mkdir()
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        for y, cells in enumerate([("Particulars", "2026", "2025"), ("Total deposits", "1,234.50", "1,100.25"),
                                   ("Total advances", "900.75", "850.10")]):
            for x, cell in enumerate(cells):
                page.insert_text((72 + 160 * x, 100 + 30 * y), cell)
        pdf.save(tmp_path / "data/pdfs/bank.pdf")
    (tmp_path / "data/manifest.json").write_text(json.dumps([{
        "doc_id": "bank", "title": "Bank results", "short": "Bank", "publisher": "Bank", "source_url": "https://example.com",
        "file": "bank.pdf"}]))
    (tmp_path / "eval/questions.json").write_text(json.dumps([{"id": "L6", "type": "lookup", "question": "Deposits in 2026?"}]))
    render(tmp_path, 72)
    return tmp_path


def reply(quote):
    return json.dumps({"answer": "Deposits were 1,234.50.", "citations": [{"doc_id": "bank", "page_num": 1, "quote": quote}]})


def test_live_answer_has_a_label_and_a_box_on_the_right_row(root):
    client = TestClient(create_app(root, FakeBackend(reply("Total deposits"))))
    result = client.post("/api/ask", json={"question": "Deposits in 2026?"}).json()
    citation = result["citations"][0]
    assert (result["mode"], result["found"], citation["label"], citation["page_num"]) == ("live", True, "Bank", 1)
    assert len(citation["boxes"]) == 1
    box = citation["boxes"][0]
    assert box["y"] < 130 / 842 < box["y"] + box["h"] + 0.01


def test_only_the_answers_own_figure_is_marked(root):
    client = TestClient(create_app(root, FakeBackend(reply("Total deposits | 1,234.50 | 1,100.25"))))
    result = client.post("/api/ask", json={"question": "Deposits in 2026?"}).json()
    assert result["figures"] == ["1234.50"]
    mark, = result["citations"][0]["figure_boxes"]
    assert mark["x"] < 240 / 595 < mark["x"] + mark["w"]


def test_invented_quote_becomes_not_found(root):
    client = TestClient(create_app(root, FakeBackend(reply("Deposits doubled"))))
    result = client.post("/api/ask", json={"question": "Deposits in 2026?"}).json()
    assert (result["answer"], result["found"], result["citations"]) == ("Not found in the documents.", False, [])


def test_without_a_model_it_shows_pages_and_says_so(root):
    client = TestClient(create_app(root))
    result = client.post("/api/ask", json={"question": "Total advances"}).json()
    assert (result["mode"], result["answer"]) == ("search", None)
    assert result["sources"] == [{"doc_id": "bank", "page_num": 1, "label": "Bank"}]
    assert client.get("/api/status").json()["live"] is False


def test_saved_answer_is_checked_again(root):
    chunk = {"doc_id": "bank", "title": "Bank results", "page_num": 1, "text": "Total deposits 1,234.50", "embed_text": ""}
    (root / "eval/answers").mkdir()
    (root / "eval/answers/2-pymupdf-hybrid.json").write_text(json.dumps({"L6": {"raw": reply("Total deposits"), "context": [chunk]}}))
    result = TestClient(create_app(root)).post("/api/ask", json={"question": " deposits in  2026 "}).json()
    assert (result["mode"], result["found"]) == ("saved", True)


def test_a_small_page_image(root):
    client = TestClient(create_app(root))
    image = client.get("/api/pages/bank/1?width=120")
    assert image.headers["content-type"] == "image/webp"
    assert client.get("/api/pages/bank/1?width=9999").status_code == 422


def test_only_known_pages_are_served(root):
    client = TestClient(create_app(root))
    assert client.get("/api/pages/bank/1").headers["content-type"] == "image/png"
    for path in ("bank/2", "other/1", "..%2F..%2Fmanifest.json/1", "bank/x"):
        assert client.get(f"/api/pages/{path}").status_code in (404, 422)
    assert client.post("/api/ask", json={"question": ""}).status_code == 422


def test_quote_box_needs_a_real_match(root):
    with pymupdf.open(root / "data/pdfs/bank.pdf") as pdf:
        assert len(find_quote(pdf[0], "| Total advances | 900.75 | 850.10 |")) == 1
        assert find_quote(pdf[0], "Net profit rose sharply this year") == []


def test_a_scan_row_with_broken_spacing_is_still_found():
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        for y, text in enumerate(["(a) lnterest on bi lls 89 369 91 9013 95", "(b) lncome on inves tments 285 79 05", "Total 1 179 48 96"]):
            page.insert_text((72, 100 + 30 * y), text)
        boxes = find_quote(page, "| (b) Income on investments | 28579.05 |")
        assert len(boxes) == 1 and boxes[0]["y"] < 128 / 842 < boxes[0]["y"] + boxes[0]["h"]
        assert find_quote(page, "| Other operating expenses | 11111.22 |") == []
