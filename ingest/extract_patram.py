"""Read every rendered page with Patram 1.5 and save one JSON record per page.

    python -m ingest.extract_patram --limit 5                 # smoke test
    python -m ingest.extract_patram                           # full run, resumes if stopped
    python -m ingest.extract_patram --strips 2 --check-with md_v1 --run-name final
                                                              # re-read dense tables in halves
    python -m ingest.extract_patram --redo truncated --max-new-tokens 12000
    python -m ingest.extract_patram --backend vllm --concurrency 8

Finished pages are skipped unless the prompt, strips, page image or model revision changed.
Pages that failed with an error are always retried.
"""

import argparse
import base64
import hashlib
import io
import json
import os
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

import jsonschema
from PIL import Image, ImageChops

from ingest.prompts import CONTINUED_TABLE_NOTE, PROMPTS, STRIP_NOTE

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "schemas/page_record.schema.json").read_text(encoding="utf-8"))
MODEL_ID = "bharatgenai/Patram1.5-7B"
# Pinned because the model runs its own code (trust_remote_code) and results must reproduce.
REVISION = "02bef1fe7f87ee19288aacca852a7314567e3d96"
CONTEXT_TOKENS = 32768
# Pages with at least this many numbers in tables are read again in strips.
DENSE_TABLE_NUMBERS = 40
# Share of the whole-page numbers that the strips must also contain. On the three test
# pages, good readings had 92% and 98%. One that skipped two whole tables had 61%.
MIN_COVERAGE = 0.8


@dataclass
class Generation:
    text: str
    hit_limit: bool
    input_tokens: int | None
    output_tokens: int | None


class HFBackend:
    """Patram through Transformers. Full weights need 20 GB+ of VRAM in total."""

    name = "hf"

    def __init__(self, model: str, revision: str, load_in_4bit: bool):
        import torch
        from transformers import AutoModelForImageTextToText, AutoProcessor, BitsAndBytesConfig

        if not torch.cuda.is_available():
            sys.exit("No CUDA GPU found. Run this on a cloud GPU.")
        # T4 and P100 cards only emulate bf16, so use fp16 there.
        native_bf16 = torch.cuda.is_bf16_supported(including_emulation=False)
        dtype = torch.bfloat16 if native_bf16 else torch.float16
        self.precision = "bf16" if native_bf16 else "fp16"
        options = {}
        if load_in_4bit:
            options["quantization_config"] = BitsAndBytesConfig(
                load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=dtype
            )
            self.precision = f"nf4-{self.precision}"

        common = {"revision": revision, "trust_remote_code": True, "token": os.environ.get("HF_TOKEN")}
        self.torch = torch
        self.processor = AutoProcessor.from_pretrained(model, **common)
        self.model = AutoModelForImageTextToText.from_pretrained(
            model, torch_dtype=dtype, device_map="auto", **options, **common
        ).eval()

    def generate(self, image: Image.Image | None, prompt: str, max_new_tokens: int) -> Generation:
        content = [{"type": "image"}] if image else []
        messages = [{"role": "user", "content": [*content, {"type": "text", "text": prompt}]}]
        text = self.processor.tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        images = {"images": [image]} if image else {}
        inputs = self.processor(text=text, **images, return_tensors="pt")
        inputs = inputs.to(self.model.device)
        input_tokens = inputs["input_ids"].shape[1]
        budget = min(max_new_tokens, CONTEXT_TOKENS - input_tokens)
        if budget <= 0:
            raise ValueError(f"page needs {input_tokens} input tokens, over the context limit")
        try:
            with self.torch.inference_mode():
                output = self.model.generate(**inputs, max_new_tokens=budget, do_sample=False)
        except self.torch.cuda.OutOfMemoryError:
            self.torch.cuda.empty_cache()
            raise
        new_tokens = output[0, input_tokens:]
        return Generation(
            text=self.processor.tokenizer.decode(new_tokens, skip_special_tokens=True),
            hit_limit=len(new_tokens) >= budget,
            input_tokens=input_tokens,
            output_tokens=len(new_tokens),
        )


class VLLMBackend:
    """Patram behind the model repo's vllm_patch/launch_vllm.sh server."""

    name = "vllm"
    precision = "server"

    def __init__(self, url: str):
        import requests

        self.requests = requests
        self.url = url.rstrip("/")
        served = requests.get(f"{self.url}/v1/models", timeout=10)
        served.raise_for_status()
        self.model = served.json()["data"][0]["id"]

    def generate(self, image: Image.Image | None, prompt: str, max_new_tokens: int) -> Generation:
        content = []
        if image:
            png = io.BytesIO()
            image.save(png, "PNG")
            data = base64.b64encode(png.getvalue()).decode()
            content.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{data}"}})
        response = self.requests.post(
            f"{self.url}/v1/chat/completions",
            json={
                "model": self.model,
                "temperature": 0,
                "max_tokens": max_new_tokens,
                "messages": [{"role": "user", "content": [*content, {"type": "text", "text": prompt}]}],
            },
            timeout=900,
        )
        if not response.ok:
            raise RuntimeError(f"vLLM returned {response.status_code}: {response.text[:500]}")
        body = response.json()
        choice, usage = body["choices"][0], body.get("usage") or {}
        return Generation(
            text=choice["message"]["content"] or "",
            hit_limit=choice["finish_reason"] == "length",
            input_tokens=usage.get("prompt_tokens"),
            output_tokens=usage.get("completion_tokens"),
        )


def split_image(image: Image.Image, count: int) -> list[Image.Image]:
    """Cut a page into horizontal strips, between lines of text rather than through them.

    The model shrinks a full 200 dpi page to fit its input size. A half page needs no shrinking.
    """
    if count == 1:
        return [image]
    grey = image.convert("L")
    # A pixel row that crosses text changes brightness many times. Blank rows and rules do not.
    edges = ImageChops.difference(grey.crop((1, 0, *grey.size)), grey.crop((0, 0, grey.width - 1, grey.height)))
    busy = edges.point(lambda value: 255 if value > 60 else 0).resize((1, grey.height), Image.Resampling.BOX)
    activity = list(busy.tobytes())
    reach = image.height // (count * 8)
    cuts = [0]
    for number in range(1, count):
        target = image.height * number // count
        cuts.append(min(range(target - reach, target + reach), key=lambda y: (activity[y], abs(y - target))))
    cuts.append(image.height)
    return [image.crop((0, top, image.width, bottom)) for top, bottom in zip(cuts, cuts[1:])]


def last_table_header(text: str) -> str | None:
    """The header and separator lines of a pipe table that runs to the end of the text."""
    lines = text.splitlines()
    start = len(lines)
    while start and lines[start - 1].strip().startswith("|"):
        start -= 1
    return "\n".join(lines[start:start + 2]) if len(lines) - start > 2 else None


def numbers_in(text: str) -> set[str]:
    return set(re.findall(r"\d[\d,]*\.?\d+", text))


def is_dense(text: str) -> bool:
    tables = [line for line in text.splitlines() if line.strip().startswith("|")]
    return len(numbers_in("\n".join(tables))) >= DENSE_TABLE_NUMBERS


def coverage(whole: str, strips: str) -> float:
    """Share of the numbers in the whole-page reading that the strips also contain."""
    expected = numbers_in(whole)
    return len(expected & numbers_in(strips)) / len(expected) if expected else 1.0


def read_checked(backend, image: Image.Image, prompt: str, whole: dict, args) -> tuple[Generation, str, float | None]:
    """Read a dense page in strips, and fall back to the whole-page reading if strips lose content.

    Whole pages are shrunk, which moves numbers to the wrong row. Strips are sharper, but
    the model can skip a table in them. Returns the reading, how it was made, and its coverage.
    """
    text = whole["markdown_text"]
    share = None
    if is_dense(text):
        for reading, carry_header in (("strips", True), ("strips_no_header", False)):
            result = read_page(backend, image, prompt, args.strips, args.max_new_tokens, carry_header)
            share = round(coverage(text, result.text), 3)
            if share >= MIN_COVERAGE and not result.hit_limit:
                return result, reading, share
    source = whole["provenance"]
    kept = Generation(text, whole["status"] == "truncated", source["input_tokens"], source["output_tokens"])
    return kept, "whole", share


def read_page(backend, image: Image.Image, prompt: str, strips: int, max_new_tokens: int,
              carry_header: bool = True) -> Generation:
    """Read a page, strip by strip if asked, and join the parts into one text."""
    page = Generation("", False, 0, 0)
    for number, strip in enumerate(split_image(image, strips), 1):
        header = last_table_header(page.text) if carry_header else None
        strip_prompt = prompt
        if strips > 1:
            strip_prompt += STRIP_NOTE.format(number=number, count=strips)
        if header:
            strip_prompt += CONTINUED_TABLE_NOTE.format(header=header)
        part = backend.generate(strip, strip_prompt, max_new_tokens)
        text = clean(part.text)
        if strips > 1 and text.lower().strip("[]. ") == "blank page":
            text = ""
        if header and text.startswith(header):
            page.text += text[len(header):]  # same table, so continue it without a second header
        else:
            page.text = f"{page.text}\n\n{text}".strip()
        page.hit_limit |= part.hit_limit or ends_in_loop(text)
        page.input_tokens += part.input_tokens or 0
        page.output_tokens += part.output_tokens or 0
    if strips > 1 and not page.text:
        page.text = "[blank page]"
    return page


def clean(text: str) -> str:
    """Remove a code fence around the whole answer. Leave everything else as the model wrote it."""
    text = text.strip()
    fenced = re.fullmatch(r"```(?:markdown|md|html)?[ \t]*\n(.*?)\n?```", text, re.DOTALL)
    return fenced.group(1).strip() if fenced and "```" not in fenced.group(1) else text


def ends_in_loop(text: str) -> bool:
    """True if the text ends with the same 4 to 200 characters at least 8 times in a row."""
    return re.search(r"(.{4,200}?)\1{7,}\s*$", text[-2000:], re.DOTALL) is not None


def classify(text: str, hit_limit: bool) -> str:
    if ends_in_loop(text):
        return "repetition"
    if hit_limit:
        return "truncated"
    if not text:
        return "error"
    return "blank" if text.lower().strip("[]. ") == "blank page" else "ok"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def is_done(path: Path, page: dict, prompt_sha: str, args) -> bool:
    if not path.exists():
        return False
    record = json.loads(path.read_text(encoding="utf-8"))
    source = record["provenance"]
    unchanged = (source["prompt_sha256"], source["strips"], source["image_sha256"], source["revision"]) == (
        prompt_sha, args.strips, page["image_sha256"], args.revision)
    return unchanged and record["status"] not in {"error", *args.redo}


def extract_page(backend, root: Path, page: dict, out: Path, args) -> dict:
    prompt = PROMPTS[args.prompt]
    started = time.perf_counter()
    text, status, error, result = "", "error", None, None
    reading, share = "whole" if args.strips == 1 else "strips", None
    try:
        image_path = root / page["image_path"]
        png = image_path.read_bytes()
        if sha256(png) != page["image_sha256"]:
            raise ValueError("page image does not match data/pages/index.jsonl, re-run render_pages")
        image = Image.open(io.BytesIO(png)).convert("RGB")
        if args.check_with:
            whole_path = out.parents[2] / args.check_with / out.parent.name / out.name
            whole = json.loads(whole_path.read_text(encoding="utf-8")) if whole_path.exists() else None
            if whole is None or whole["status"] == "error":
                raise ValueError(f"no whole-page reading in run {args.check_with!r}, make that run first")
            result, reading, share = read_checked(backend, image, prompt, whole, args)
        else:
            result = read_page(backend, image, prompt, args.strips, args.max_new_tokens)
        text = result.text
        status = classify(text, result.hit_limit)
        if status == "error":
            error = "model returned no text"
    except Exception as exc:  # one bad page must not stop a paid GPU run
        error = f"{type(exc).__name__}: {exc}"

    record = {
        "doc_id": page["doc_id"],
        "page_num": page["page_num"],
        "markdown_text": text,
        "image_path": page["image_path"],
        "status": status,
        "error": error,
        "provenance": {
            "model_id": MODEL_ID,
            "revision": args.revision,
            "backend": backend.name,
            "precision": backend.precision,
            "prompt_id": args.prompt,
            "prompt_sha256": sha256(prompt.encode()),
            "strips": args.strips,
            "reading": reading,
            "coverage": share,
            "image_sha256": page["image_sha256"],
            "max_new_tokens": args.max_new_tokens,
            "input_tokens": result.input_tokens if result else None,
            "output_tokens": result.output_tokens if result else None,
            "seconds": round(time.perf_counter() - started, 2),
        },
    }
    jsonschema.validate(record, SCHEMA)
    out.parent.mkdir(parents=True, exist_ok=True)
    partial = out.with_suffix(".tmp")
    partial.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(partial, out)  # a stopped run never leaves half a record
    return record


def run(root: Path, args, make_backend) -> int:
    index = root / "data/pages/index.jsonl"
    if not index.exists():
        sys.exit("data/pages/index.jsonl is missing. Run: python -m ingest.render_pages")
    pages = [json.loads(line) for line in index.read_text(encoding="utf-8").splitlines()]
    if args.doc:
        pages = [page for page in pages if page["doc_id"] in args.doc]
    if args.pages:
        pages = [page for page in pages if page["page_num"] in args.pages]
    shard, shards = map(int, args.shard.split("/"))
    pages = pages[shard::shards]

    default_run = args.prompt + (f"_strips{args.strips}" if args.strips > 1 else "")
    run_dir = root / "data/extracted" / (args.run_name or default_run)
    prompt_sha = sha256(PROMPTS[args.prompt].encode())
    jobs = []
    for page in pages:
        out = run_dir / page["doc_id"] / f"p{page['page_num']:04d}.json"
        if not is_done(out, page, prompt_sha, args):
            jobs.append((page, out))
    print(f"{len(pages)} pages selected, {len(pages) - len(jobs)} already done")
    jobs = jobs[:args.limit]
    if not jobs:
        return 0

    deadline = time.monotonic() + args.stop_after * 60 if args.stop_after else float("inf")

    def extract_in_time(page: dict, out: Path) -> dict | None:
        return extract_page(backend, root, page, out, args) if time.monotonic() < deadline else None

    backend = make_backend()
    statuses = Counter()
    started = time.perf_counter()
    workers = args.concurrency if backend.name == "vllm" else 1
    with ThreadPoolExecutor(workers) as pool:
        futures = [pool.submit(extract_in_time, page, out) for page, out in jobs]
        try:
            for count, future in enumerate(as_completed(futures), 1):
                record = future.result()
                if record is None:
                    statuses["not started"] += 1
                    continue
                source = record["provenance"]
                statuses[record["status"]] += 1
                print(f"[{count}/{len(jobs)}] {record['doc_id']} p{record['page_num']} {record['status']} "
                      f"{source['reading']} "
                      f"in={source['input_tokens']} out={source['output_tokens']} {source['seconds']}s "
                      f"{record['error'] or ''}", flush=True)
        except BaseException:
            pool.shutdown(wait=False, cancel_futures=True)  # Ctrl-C drops the queued pages
            raise

    minutes = (time.perf_counter() - started) / 60
    done = len(jobs) - statuses["not started"]
    print(f"{dict(statuses)} at {done / minutes:.1f} pages/min, saved in {run_dir}")
    if statuses["not started"]:
        print("Time limit reached. Run the same command again to continue.")
    return 1 if statuses["error"] else 0


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--backend", choices=["hf", "vllm"], default="hf")
    parser.add_argument("--model", default=MODEL_ID, help="Hub ID or local folder (hf backend)")
    parser.add_argument("--revision", default=REVISION)
    parser.add_argument("--load-in-4bit", action="store_true", help="fits one 16 GB GPU, may cost accuracy")
    parser.add_argument("--url", default="http://localhost:8000", help="vLLM server")
    parser.add_argument("--concurrency", type=int, default=8, help="parallel requests (vllm backend)")
    parser.add_argument("--prompt", choices=sorted(PROMPTS), default="md_v1")
    parser.add_argument("--strips", type=int, default=1, help="cut each page into this many horizontal parts")
    parser.add_argument("--check-with", metavar="RUN", help="finished whole-page run to compare the strips with")
    parser.add_argument("--stop-after", type=float, metavar="MINUTES", help="start no new page after this long")
    parser.add_argument("--run-name", help="output folder, defaults to the prompt ID and strips")
    parser.add_argument("--max-new-tokens", type=int, default=8192, help="per page, or per strip")
    parser.add_argument("--doc", action="append", help="only this doc_id, repeatable")
    parser.add_argument("--pages", type=lambda text: {int(n) for n in text.split(",")}, help="e.g. 2,3,4")
    parser.add_argument("--limit", type=int, help="stop after this many pages")
    parser.add_argument("--shard", default="0/1", help="i/n: this process takes every n-th page from i")
    parser.add_argument("--redo", action="append", default=[], choices=["truncated", "repetition", "blank"])
    parser.add_argument("--root", type=Path, default=ROOT, help="folder with data/ and eval/, for another document set")
    return parser.parse_args(argv)


if __name__ == "__main__":
    cli = parse_args()
    if cli.backend == "vllm":
        sys.exit(run(cli.root, cli, lambda: VLLMBackend(cli.url)))
    sys.exit(run(cli.root, cli, lambda: HFBackend(cli.model, cli.revision, cli.load_in_4bit)))
