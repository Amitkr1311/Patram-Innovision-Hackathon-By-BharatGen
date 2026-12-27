"""Have Patram answer every question with every system. Needs a GPU, resumes if stopped.

    python -m eval.generate_answers
"""

import argparse
import hashlib
import json
import time
from dataclasses import asdict
from pathlib import Path

from eval.run_eval import answers_path, load_questions
from rag.answer import SECOND_LOOK, answer_question, build_prompt, pick_context
from rag.ask import add_backend_options, make_backend
from rag.pages import ROOT
from rag.systems import FULL_SYSTEM, SYSTEMS, build


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--system", action="append", choices=SYSTEMS, help="only this system, repeatable")
    parser.add_argument("--stop-after", type=float, default=float("inf"), metavar="MINUTES")
    parser.add_argument("--max-new-tokens", type=int, default=600)
    add_backend_options(parser)
    parser.add_argument("--root", type=Path, default=ROOT, help="folder with data/ and eval/, for another document set")
    args = parser.parse_args()
    questions = load_questions(args.root)
    # The benchmark has American filings. Everything else in the prompt is the same.
    subject = {} if args.root.resolve() == ROOT else {"subject": "company annual reports"}

    # Load all systems before the model, so that a missing page shows up at once.
    indexes = {}
    for name in args.system or SYSTEMS:
        try:
            indexes[name] = build(name, args.root)
        except FileNotFoundError as error:
            print(f"skipped {name}: {error}", flush=True)
    if not indexes:
        raise SystemExit("No system has all its pages.")
    backend = make_backend(args)
    deadline = time.monotonic() + args.stop_after * 60
    for name, index in indexes.items():
        path = answers_path(name, args.root)
        path.parent.mkdir(parents=True, exist_ok=True)
        saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        for number, question in enumerate(questions, 1):
            ranked = index.search(question["question"])
            second_look = name == FULL_SYSTEM
            prompt = build_prompt(question["question"], pick_context(ranked), **subject)
            prompt += SECOND_LOOK if second_look else ""
            digest = hashlib.sha256(prompt.encode()).hexdigest()
            if saved.get(question["id"], {}).get("prompt_sha256") == digest:
                continue
            if time.monotonic() > deadline:
                print("Time limit reached. Run the same command again to continue.")
                return
            started = time.perf_counter()
            answer = answer_question(question["question"], ranked, second_look=second_look, **subject,
                                     generate=lambda text: backend.generate(None, text, args.max_new_tokens).text)
            seconds = round(time.perf_counter() - started, 1)
            saved[question["id"]] = {"prompt_sha256": digest, "precision": backend.precision, "seconds": seconds,
                                     **answer, "context": [asdict(chunk) for chunk in answer["context"]]}
            path.write_text(json.dumps(saved, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"{name} [{number}/{len(questions)}] {question['id']} {seconds}s", flush=True)


if __name__ == "__main__":
    main()
