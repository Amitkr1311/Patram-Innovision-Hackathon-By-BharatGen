"""The API and, once it is built, the web page.

    uvicorn api.main:app --port 8000

Settings, as environment variables:
    PATRAM_URL=http://localhost:8000   use Patram on a vLLM server
    PATRAM_LOCAL=1                     load Patram in this process, needs a GPU

With neither, questions from eval/questions.json get their saved Patram answer, and any
other question gets the pages that the search found.
"""

import io
import json
import os
import threading
from functools import lru_cache
from pathlib import Path

import pymupdf
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel, Field

from eval.run_eval import answers_path, load_questions
from ingest.extract_patram import MODEL_ID, REVISION, HFBackend, VLLMBackend
from rag.answer import answer_question, check, numbers, parse, pick_context
from rag.chunks import Chunk
from rag.locate import find_figures, find_quote
from rag.pages import ROOT
from rag.systems import FULL_SYSTEM, build

# Used until Patram has read every page.
FALLBACK_SYSTEM = "2 pymupdf+hybrid"
# Example questions for the start page, and what each one shows.
EXAMPLES = {"T3": "A figure in a scanned table", "T5": "One row of an RBI table", "H2": "Asked in Hindi, answered from a scan",
            "U1": "Not in these documents"}
CACHE = {"Cache-Control": "max-age=3600"}


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)


def backend_from_settings():
    if url := os.environ.get("PATRAM_URL"):
        return VLLMBackend(url)
    if os.environ.get("PATRAM_LOCAL"):
        return HFBackend(MODEL_ID, REVISION, False)
    return None


def create_app(root: Path = ROOT, backend=None) -> FastAPI:
    app = FastAPI(title="PramaanPage")
    documents = {doc["doc_id"]: doc for doc in json.loads((root / "data/manifest.json").read_text(encoding="utf-8"))}
    index_file = root / "data/pages/index.jsonl"
    if not index_file.exists():
        raise RuntimeError(f"{index_file} is missing. Run: python -m ingest.render_pages")
    pages = {(row["doc_id"], row["page_num"]): row
             for row in map(json.loads, index_file.read_text(encoding="utf-8").splitlines())}
    system = FULL_SYSTEM
    try:
        index = build(system, root)
    except FileNotFoundError:
        system = FALLBACK_SYSTEM
        index = build(system, root)
    index.search("warm up")  # loads the search model now, not during the first question
    questions = load_questions(root)
    saved_file = answers_path(system, root)
    saved = json.loads(saved_file.read_text(encoding="utf-8")) if saved_file.exists() else {}
    saved = {plain(q["question"]): saved[q["id"]] for q in questions if q["id"] in saved}
    one_at_a_time = threading.Lock()  # one GPU, one answer

    def label(doc_id: str) -> str:
        return documents[doc_id].get("short", documents[doc_id]["title"])

    def cite(citation: dict, figures: set[str]) -> dict:
        """Add where the quote is on the page, and where the answer's own numbers are in it."""
        doc_id, page_num = citation["doc_id"], citation["page_num"]
        with pymupdf.open(root / "data/pdfs" / documents[doc_id]["file"]) as pdf:
            boxes = find_quote(pdf[page_num - 1], citation["quote"])
            marks = find_figures(pdf[page_num - 1], figures, boxes)
        return citation | {"label": label(doc_id), "boxes": boxes, "figure_boxes": marks}

    def present(question: str, mode: str, result: dict, context: list[Chunk]) -> dict:
        figures = numbers(result["answer"] or "") - numbers(question)
        quoted = set().union(*(numbers(citation["quote"]) for citation in result["citations"]))
        sources = dict.fromkeys((chunk.doc_id, chunk.page_num) for chunk in context)
        return {
            "question": question,
            "mode": mode,
            "answer": result["answer"],
            "found": bool(result["citations"]),
            "numbers_checked": result["numbers_checked"],
            "figures": sorted(figures & quoted),
            "citations": [cite(citation, figures & quoted) for citation in result["citations"]],
            "sources": [{"doc_id": doc_id, "page_num": page_num, "label": label(doc_id)} for doc_id, page_num in sources],
        }

    def saved_answer(question: str) -> dict | None:
        entry = saved.get(plain(question))
        if entry is None:
            return None
        context = [Chunk(**chunk) for chunk in entry["context"]]
        return present(question, "saved", check(parse(entry["raw"], True), context, True, question), context)

    by_id = {q["id"]: q["question"] for q in questions}
    examples = [{"question": by_id[id_], "note": note} for id_, note in EXAMPLES.items() if id_ in by_id]
    # The start page opens with this answer: the first example whose figure can be marked on its page.
    cover = next((answer for example in examples if (answer := saved_answer(example["question"]))
                  and answer["citations"] and answer["citations"][0]["figure_boxes"]), None)

    @app.get("/api/status")
    def status() -> dict:
        numbers: dict[str, list[int]] = {}
        for doc_id, page_num in pages:
            numbers.setdefault(doc_id, []).append(page_num)
        return {
            "live": backend is not None,
            "read_by_patram": system == FULL_SYSTEM,
            "examples": examples,
            "cover": cover,
            "documents": [{"doc_id": doc_id, "label": label(doc_id), "title": doc["title"], "publisher": doc["publisher"],
                           "source_url": doc["source_url"], "pages": numbers[doc_id]}
                          for doc_id, doc in documents.items() if doc_id in numbers],
        }

    @app.post("/api/ask")
    def ask(body: Question) -> dict:
        question = body.question.strip()
        if backend is not None:
            ranked = index.search(question)
            with one_at_a_time:
                reply = answer_question(question, ranked, second_look=True,
                                        generate=lambda text: backend.generate(None, text, 600).text)
            context = reply["context"]
            return present(question, "live", check(parse(reply["raw"], True), context, True, question), context)
        if answer := saved_answer(question):
            return answer
        nothing = {"answer": None, "citations": [], "numbers_checked": True}
        return present(question, "search", nothing, pick_context(index.search(question)))

    @lru_cache(maxsize=512)
    def small_image(path: Path, width: int) -> bytes:
        with Image.open(path) as image:
            image.thumbnail((width, 4 * width))
            image.convert("RGB").save(file := io.BytesIO(), "WEBP", quality=80)
        return file.getvalue()

    @app.get("/api/pages/{doc_id}/{page_num}")
    def page_image(doc_id: str, page_num: int, width: int | None = Query(None, ge=80, le=1600)) -> Response:
        # Only pages in the index are served, so the address cannot reach any other file.
        page = pages.get((doc_id, page_num))
        if page is None or not (root / page["image_path"]).exists():
            raise HTTPException(404, "No such page")
        path = root / page["image_path"]
        if width:
            return Response(small_image(path, width), media_type="image/webp", headers=CACHE)
        return FileResponse(path, media_type="image/png", headers=CACHE)

    site = ROOT / "web/out"
    if site.exists():
        app.mount("/", StaticFiles(directory=site, html=True))
    return app


def plain(question: str) -> str:
    return " ".join(question.lower().split()).rstrip("?। ")


def __getattr__(name: str):
    # Built on first use, so that tests can import this file without loading an index.
    if name == "app":
        return create_app(backend=backend_from_settings())
    raise AttributeError(name)
