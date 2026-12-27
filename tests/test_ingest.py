import io
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pymupdf
import pytest
from PIL import Image, ImageDraw

from eval.score_parse import score_page
from ingest.download_pdfs import download
from ingest.extract_patram import (Generation, VLLMBackend, classify, clean, parse_args, read_page, run,
                                   split_image)
from ingest.render_pages import parse_pages, render


class FakeBackend:
    name, precision = "hf", "test"

    def __init__(self, text="# Page\n₹ 1,234 crore", fail=False):
        self.text, self.fail, self.calls = text, fail, 0

    def generate(self, image, prompt, max_new_tokens):
        self.calls += 1
        if self.fail:
            raise RuntimeError("boom")
        return Generation(self.text, False, 100, 10)


@pytest.fixture
def root(tmp_path):
    (tmp_path / "data/pdfs").mkdir(parents=True)
    with pymupdf.open() as pdf:
        for number in range(1, 5):
            pdf.new_page().insert_text((72, 72), f"Page {number} " + "text " * 20)
        pdf.save(tmp_path / "data/pdfs/a.pdf")
    manifest = [{"doc_id": "doc-a", "file": "a.pdf", "pages": "2-4"}]
    (tmp_path / "data/manifest.json").write_text(json.dumps(manifest))
    render(tmp_path, 72)
    return tmp_path


def records(root, name="md_v1"):
    paths = sorted((root / "data/extracted" / name).rglob("*.json"))
    return [json.loads(path.read_text(encoding="utf-8")) for path in paths]


def test_page_numbers_follow_the_source_pdf(root):
    assert run(root, parse_args([]), FakeBackend) == 0
    saved = records(root)
    assert [record["page_num"] for record in saved] == [2, 3, 4]
    assert saved[0]["image_path"] == "data/pages/doc-a/p0002.png"
    assert saved[0]["markdown_text"] == "# Page\n₹ 1,234 crore"


def test_resume_skips_done_pages_and_retries_errors(root):
    assert run(root, parse_args(["--limit", "1"]), lambda: FakeBackend(fail=True)) == 1
    assert "boom" in records(root)[0]["error"]
    backend = FakeBackend()
    run(root, parse_args([]), lambda: backend)
    run(root, parse_args([]), lambda: backend)
    assert backend.calls == 3


def test_interrupt_drops_queued_pages(root):
    class Interrupted(FakeBackend):
        def generate(self, *args):
            self.calls += 1
            time.sleep(0.2)
            raise KeyboardInterrupt

    backend = Interrupted()
    with pytest.raises(KeyboardInterrupt):
        run(root, parse_args([]), lambda: backend)
    assert backend.calls < 3


def test_new_page_image_or_revision_is_extracted_again(root):
    backend = FakeBackend()
    run(root, parse_args([]), lambda: backend)
    render(root, 100)
    run(root, parse_args([]), lambda: backend)
    run(root, parse_args(["--revision", "other"]), lambda: backend)
    assert backend.calls == 9


def test_shards_cover_every_page_once(root):
    for shard in ("0/2", "1/2"):
        backend = FakeBackend()
        run(root, parse_args(["--shard", shard]), lambda: backend)
        assert backend.calls == (2 if shard == "0/2" else 1)
    assert len(records(root)) == 3


def test_parse_pages():
    assert parse_pages("1-3, 7", 10) == [1, 2, 3, 7]
    assert parse_pages(None, 2) == [1, 2]
    with pytest.raises(ValueError):
        parse_pages("9-11", 10)


def test_clean_and_classify():
    assert clean("```markdown\n# A\n```") == "# A"
    assert clean("text\n```\ncode\n```") == "text\n```\ncode\n```"
    assert classify("[blank page]", False) == "blank"
    assert classify("", False) == "error"
    assert classify("half a table", True) == "truncated"
    assert classify("Intro\n" + "| Total | 5 |\n" * 30, True) == "repetition"
    table = "| Item | Rs |\n|---|---|\n" + "".join(f"| Row {i} | {i * 7} |\n" for i in range(40))
    assert classify(table, False) == "ok"


def test_vllm_backend_over_http(root):
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def reply(self, body):
            data = json.dumps(body).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self.reply({"data": [{"id": "patram"}]})

        def do_POST(self):
            seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.reply({"choices": [{"message": {"content": "cut off"}, "finish_reason": "length"}],
                        "usage": {"prompt_tokens": 9, "completion_tokens": 4}})

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        run(root, parse_args(["--backend", "vllm"]),
            lambda: VLLMBackend(f"http://127.0.0.1:{server.server_port}"))
    finally:
        server.shutdown()
    assert {record["status"] for record in records(root)} == {"truncated"}
    assert len(seen) == 3 and seen[0]["model"] == "patram" and seen[0]["temperature"] == 0


def test_scan_with_hidden_text_is_still_a_scan(tmp_path):
    (tmp_path / "data/pdfs").mkdir(parents=True)
    picture = io.BytesIO()
    Image.new("RGB", (300, 400), "white").save(picture, "PNG")
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_image(page.rect, stream=picture.getvalue(), keep_proportion=False)
        page.insert_text((72, 72), "AUOITEO RESULTS " * 5, render_mode=3)
        pdf.new_page().insert_text((72, 72), "Digital page")
        pdf.save(tmp_path / "data/pdfs/a.pdf")
    manifest = [{"doc_id": "a", "file": "a.pdf"}, {"doc_id": "b", "file": "missing.pdf"}]
    (tmp_path / "data/manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(FileNotFoundError):
        render(tmp_path, 72)
    assert [row["is_scan"] for row in render(tmp_path, 72, skip_missing=True)] == [True, False]


def test_download_checks_files(tmp_path, capsys):
    pdfs = tmp_path / "data/pdfs"
    pdfs.mkdir(parents=True)
    path = tmp_path / "data/manifest.json"
    path.write_text(json.dumps([{"doc_id": "a", "file": "a.pdf", "source_url": "https://x", "browser_only": True}]))
    assert download(tmp_path) == 1 and "open in your browser" in capsys.readouterr().out
    (pdfs / "a.pdf").write_bytes(b"<html>blocked</html>")
    assert download(tmp_path) == 1 and "not a PDF" in capsys.readouterr().out
    (pdfs / "a.pdf").write_bytes(b"%PDF-1")
    assert download(tmp_path) == 0 and "sha256" in json.loads(path.read_text())[0]
    (pdfs / "a.pdf").write_bytes(b"%PDF-2")
    assert download(tmp_path) == 1 and "checksum differs" in capsys.readouterr().out


def test_split_cuts_between_lines_and_loses_nothing():
    image = Image.new("RGB", (400, 400), "white")
    draw = ImageDraw.Draw(image)
    for y in range(8, 400, 24):
        for x in range(10, 390, 8):
            draw.rectangle((x, y, x + 3, y + 12), fill="black")
    top, bottom = split_image(image, 2)
    assert top.height + bottom.height == 400
    assert (top.height - 8) % 24 > 12  # in the gap below a line
    assert len(split_image(image, 1)) == 1


def test_strips_continue_a_table_under_one_header():
    header = "| Item | FY26 |\n|---|---|"
    answers = [f"# Title\n\n{header}\n| A | 1 |", f"{header}\n| B | 2 |\n\nNote"]
    prompts = []

    class Strips:
        def generate(self, image, prompt, max_new_tokens):
            prompts.append(prompt)
            return Generation(answers[len(prompts) - 1], len(prompts) == 1, 10, 5)

    page = read_page(Strips(), Image.new("RGB", (50, 100), "white"), "Read.", 2, 100)
    assert page.text == f"# Title\n\n{header}\n| A | 1 |\n| B | 2 |\n\nNote"
    assert header not in prompts[0] and header in prompts[1]
    assert page.hit_limit and page.input_tokens == 20


def test_changing_strips_reads_the_page_again(root):
    backend = FakeBackend()
    for strips in ("1", "2"):
        run(root, parse_args(["--strips", strips, "--pages", "3", "--run-name", "same"]), lambda: backend)
    assert backend.calls == 3
    assert [record["page_num"] for record in records(root, "same")] == [3]


def test_score_needs_the_right_row_and_column():
    labels = [{"label": "Interest earned", "values": [10.5, None]}, {"label": "Others", "values": [-2, 3]}]
    good = "| 1 | Interest earned (a) | 10.50 | - |\n|---|---|---|---|\n| (a) | Others | (2) | 3 |"
    shifted = "| 1 | Interest earned (a) | | |\n|---|---|---|---|\n| (a) | Others | 10.50 | 3 |"
    html = "<table><tr><td>Interest earned</td><td>10.5</td><td></td></tr><tr><td>Others</td><td>-2</td><td>3</td></tr></table>"
    assert score_page(good, labels)["right"] == score_page(html, labels)["right"] == 4
    assert score_page(shifted, labels) == {"cells": 4, "right": 2, "numbers": 3, "numbers_right": 1}


def test_score_keeps_rows_whose_label_starts_with_dashes():
    labels = [{"label": "of which provisions", "values": [5]}]
    assert score_page("| Item | FY |\n|:---|---:|\n| ---of which provisions | 5 |", labels)["right"] == 1


def test_check_with_keeps_strips_only_when_nothing_is_lost(root):
    dense = "| Item | FY |\n|---|---|\n" + "".join(f"| Row {n} | {n}.50 |\n" for n in range(10, 70))
    half = dense[: len(dense) // 2]

    def final(case, whole, *answers):
        run(root, parse_args(["--pages", "2", "--run-name", f"{case}-whole"]), lambda: FakeBackend(whole))
        replies = iter(answers)
        backend = FakeBackend()
        backend.generate = lambda *args: Generation(next(replies), False, 10, 10)
        run(root, parse_args(["--pages", "2", "--strips", "2", "--check-with", f"{case}-whole", "--run-name", case]),
            lambda: backend)
        assert next(replies, None) is None  # every prepared answer was used
        return records(root, case)[0]

    good = final("good", dense, dense, "Note")
    assert good["provenance"]["reading"] == "strips" and good["markdown_text"].endswith("Note")
    retried = final("retried", dense, half, "", dense, "")
    assert retried["provenance"]["reading"] == "strips_no_header"
    lost = final("lost", dense, half, "x", half, "y")
    assert lost["provenance"]["reading"] == "whole" and lost["provenance"]["coverage"] < 0.8
    assert lost["markdown_text"] == dense.strip()
    plain = final("plain", "Plain text page")  # not dense, so no GPU work at all
    assert plain["provenance"]["reading"] == "whole" and plain["markdown_text"] == "Plain text page"


def test_check_with_needs_the_whole_page_run(root):
    assert run(root, parse_args(["--check-with", "md_v1", "--strips", "2", "--run-name", "final"]), FakeBackend) == 1
    assert "make that run first" in records(root, "final")[0]["error"]


def test_stop_after_leaves_the_rest_for_the_next_run(root, capsys):
    assert run(root, parse_args(["--stop-after", "0.0000001"]), FakeBackend) == 0
    assert "Time limit reached" in capsys.readouterr().out
    backend = FakeBackend()
    run(root, parse_args([]), lambda: backend)
    assert backend.calls == 3
