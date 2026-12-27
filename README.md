# PramaanPage: cited answers from Indian financial documents

*Pramaan* (प्रमाण) is Hindi for proof: every answer comes with the page that proves it.

Patram 1.5 reads each PDF page as an image. The system then answers questions
across documents and cites the exact pages. Built for Track 2 of the Patram
Innovision Hackathon.

Status: complete. All seven systems have answers for our own questions and for FinanceBench.

## Layout

```
ingest/      download_pdfs.py, render_pages.py, extract_patram.py, prompts.py
notebooks/   kaggle_parse_test.ipynb compares reading methods, kaggle_read_half1.ipynb
             and kaggle_read_half2.ipynb read all pages, kaggle_answers.ipynb answers
schemas/     page_record.schema.json
api/         main.py, the API, which also serves the web page
web/         the web page (Next.js)
tests/
data/
  manifest.json   which PDFs, which pages, where they came from
  pdfs/           not committed
  pages/          page PNGs and index.jsonl, not committed
  text_layer.jsonl  the text each PDF holds itself, for the baselines
  index/          search vectors, so that the evaluation starts quickly
  extracted/      Patram output, committed so the evaluation runs without a GPU
rag/         pages.py, chunks.py, search.py, answer.py, and ask.py to ask one question
eval/        parse_labels.json and score_parse.py check table reading
             questions.json, generate_answers.py (GPU), run_eval.py prints all results
```

## 1. Get the documents

```bash
pip install -r requirements.txt
python -m ingest.download_pdfs
```

`data/manifest.json` lists the public documents used here. RBI only serves PDFs to
a browser, so the script prints those links and the file name to save each one as.
Run it again afterwards to check them.

To use your own PDF, put it in `data/pdfs/` and add an entry with `doc_id`, `title`,
`publisher`, `source_url` and `file`. Add `pages`, such as `"1-12,40"`, to use only
part of it. Page numbers are 1-based positions in the PDF file, not the numbers
printed on the pages.

## 2. Render the pages

```bash
python -m ingest.render_pages
```

## 3. Read the pages with Patram 1.5

Needs a GPU with 20 GB or more of memory, or two 16 GB GPUs. Accept the terms at
https://huggingface.co/bharatgenai/Patram1.5-7B and set `HF_TOKEN` first.

```bash
pip install -r requirements-gpu.txt
python -m ingest.extract_patram --limit 5   # check these five by eye
python -m ingest.extract_patram             # every page whole, resumes if stopped
python -m ingest.extract_patram --strips 2 --check-with md_v1 --run-name final   # dense tables again, in halves
```

To use Kaggle's free GPUs, make a zip, upload it as a private Kaggle dataset, and
import `notebooks/kaggle_read_half1.ipynb` and `kaggle_read_half2.ipynb`. They can
run at the same time. Unpack both results into the project, make the zip again, and
run `notebooks/kaggle_answers.ipynb`:

```bash
tar --exclude=__pycache__ -acf kaggle_upload.zip ingest rag eval schemas requirements.txt requirements-gpu.txt data/manifest.json data/text_layer.jsonl data/pdfs data/extracted data/index
```

On a single 16 GB GPU add `--load-in-4bit`. Each record stores the precision used.

## 4. Evaluate

```bash
python -m eval.generate_answers   # GPU, writes eval/answers
python -m eval.run_eval           # no GPU, prints every result
```

`run_eval` works straight from a clone, after `pip install -r requirements.txt`. It needs
neither the PDFs nor a GPU. The first run downloads the search model (about 470 MB).

The questions, their answers and the pages that contain them are in
`eval/questions.json`. Seven systems are compared, defined in `rag/systems.py`. System 7 was designed
after reading the mistakes of the others on these questions, so its fair test is FinanceBench.

Part of the public benchmark FinanceBench is in `benchmarks/financebench`, with its own
[notes](benchmarks/financebench/README.md). Every script takes `--root` to run on it:

```bash
python -m ingest.download_pdfs --root benchmarks/financebench
python -m eval.run_eval --root benchmarks/financebench
```

On Kaggle, `notebooks/kaggle_financebench.ipynb` does all GPU steps for it, and
`notebooks/kaggle_financebench7.ipynb` answers with system 7 only, from the committed page readings
(add `benchmarks/financebench/data/extracted` and `data/index` to the zip). It needs its own small zip:

```bash
tar --exclude=__pycache__ -acf kaggle_financebench.zip ingest rag eval schemas requirements.txt requirements-gpu.txt benchmarks/financebench/README.md benchmarks/financebench/eval benchmarks/financebench/data/manifest.json benchmarks/financebench/data/text_layer.jsonl
```

## 5. Ask a question

```bash
python -m rag.ask "What dividend did SBI declare for 2025-26?" --search-only   # no GPU
python -m rag.ask "What dividend did SBI declare for 2025-26?"                 # GPU
```

## 6. Open the web page

```bash
cd web && npm install && npm run build && cd ..
python -m uvicorn api.main:app --port 8000   # then open http://localhost:8000
```

Click a `[Document | Page]` badge to see the page. The quoted row is highlighted and the answer's
figure is circled. Rows on poor scans cannot always be marked, and the page then says so. The
question is part of the address, so an answer can be bookmarked.

Without a GPU, the evaluation questions show Patram's saved answers and any other question
shows the closest pages. For live answers set `PATRAM_URL` to a vLLM server, or
`PATRAM_LOCAL=1` on a machine with a GPU.

## Tests

```bash
python -m pytest tests
```

## Licence

The code is under the [MIT licence](LICENSE). It does not cover material from others: the text of
the source documents belongs to their publishers, the FinanceBench questions are under
[CC BY-NC 4.0](benchmarks/financebench/README.md), and Patram 1.5 has its own terms.
