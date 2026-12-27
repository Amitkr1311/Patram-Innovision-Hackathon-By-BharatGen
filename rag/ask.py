"""Ask one question.

    python -m rag.ask "What dividend did SBI declare for 2025-26?" --search-only   # no GPU
    python -m rag.ask "What dividend did SBI declare for 2025-26?" --backend vllm
"""

import argparse
import json

from ingest.extract_patram import MODEL_ID, REVISION, HFBackend, VLLMBackend
from rag.answer import answer_question, check, parse, pick_context
from rag.systems import FULL_SYSTEM, SYSTEMS, build


def add_backend_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--backend", choices=["hf", "vllm"], default="hf")
    parser.add_argument("--url", default="http://localhost:8000", help="vLLM server")


def make_backend(args):
    return VLLMBackend(args.url) if args.backend == "vllm" else HFBackend(MODEL_ID, REVISION, False)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("question")
    parser.add_argument("--system", choices=SYSTEMS, default=FULL_SYSTEM)
    parser.add_argument("--search-only", action="store_true", help="show the pages found, without an answer")
    add_backend_options(parser)
    args = parser.parse_args()

    ranked = build(args.system).search(args.question)
    context = pick_context(ranked)
    if args.search_only:
        for chunk in context:
            print(f"\n[{chunk.doc_id} | Page {chunk.page_num}]\n{chunk.text[:400]}")
        return
    backend = make_backend(args)
    reply = answer_question(args.question, ranked, second_look=args.system == FULL_SYSTEM,
                            generate=lambda text: backend.generate(None, text, 600).text)
    print(json.dumps(check(parse(reply["raw"], True), reply["context"], True), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
