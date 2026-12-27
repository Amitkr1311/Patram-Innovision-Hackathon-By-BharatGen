# FinanceBench, part

27 questions from the public benchmark [FinanceBench](https://github.com/patronus-ai/financebench)
(Islam et al., 2023, [arXiv:2311.11944](https://arxiv.org/abs/2311.11944)), over 24 American annual reports.
The questions and official answers are theirs, under
[CC BY-NC 4.0](https://huggingface.co/datasets/PatronusAI/financebench).

**Questions.** Every `metrics-generated` question whose evidence is on a single page. Nothing was
picked by hand. 14 ask for a printed figure (`read`), 13 need a calculation (`calculate`).

**Pages.** For each question: the page with the evidence, the page before it and the page after it.
Every system searches the same pages. This is much easier than searching whole reports, so the
scores cannot be compared with published FinanceBench results.

**What we added.** Page numbers count from 1 here, and from 0 in the original. `answer` lists the
accepted ways to write the official answer. `inputs` are the printed figures it depends on. All
official answers were recomputed from the PDFs, and all matched.

**Scoring.** The answer must contain an accepted value. When a report prints thousands or millions
and the question asks for another unit, the answer must have the right unit. No model is a judge.
