# PramaanPage: answers from scanned Indian financial documents, with the page as proof

Patram Innovision Hackathon, Track 2: Read, then retrieve. Code: [GitHub](https://github.com/Amitkr1311/Patram-Innovision-Hackathon-By-BharatGen) · Video: [YouTube, 3 minutes](https://youtu.be/3066-KBc4kI) · Slides: [PDF](https://drive.google.com/file/d/1lt4H6yWjKpGGoQeHMp6E1BD0t18GlHEq/view?usp=sharing)

## Problem

Indian banks and companies often publish their results as scans. A scan can look perfect and still be useless to a search tool. In State Bank of India's results for 2025-26, SBI reports a profit of ₹4,593.22 crore on its Yes Bank stake. The hidden text behind the scan reads the ₹ sign as a 7. A tool that trusts it answers 74,593.22 crore, and our baseline did exactly that.

PramaanPage (*pramaan* is Hindi for proof) takes questions in English or Hindi, shows the page behind every answer, and says "Not found in the documents" when the answer is not there.

**Main finding:** reading pages with Patram and keeping tables whole raised correct, cited answers from 7 to 13 of 26. Three fixes aimed at the mistakes that were left raised this to 18. Every system still refused all 6 questions that have no answer in the documents. On the public benchmark, keeping tables whole helped search just as clearly (every needed value found for 27 of 27 questions, up from 19), but no system answered more than 4 of the 27 correctly.

## Approach

1. **Read.** Patram 1.5 (7B) turns each page image into Markdown. Pages with dense tables are read a second time, cut into two halves between lines of text. If the halves lose more than 20% of the numbers in the whole-page reading, they are rejected.
2. **Split.** Tables are cut into groups of up to 12 rows. Every group keeps its title, units, column headers and section name.
3. **Search.** Meaning-based search (multilingual-e5-small) and keyword search (BM25) are combined by rank.
4. **Answer.** Patram answers from the pages found, and quotes its source. Code then looks for every quote in the text of those pages. An answer without a confirmed quote becomes "Not found".

The document set has 15 public documents from SBI, NSE, SEBI, RBI and the Ministry of Finance: 184 pages, 57 of them scans.

## Results

Without a GPU, three commands print these tables in order: `python -m eval.score_parse`, `python -m eval.run_eval`, and `python -m eval.run_eval --root benchmarks/financebench`. Fixed rules do the scoring, not another model.

**Reading tables.** 255 numbers on three scanned SBI pages, each checked for the right row and column.

| How Patram read the page | Page 2 | Page 3 | Page 4 | All |
|---|---|---|---|---|
| Whole page | 19/77 | 76/97 | 80/81 | 175/255 (69%) |
| Two halves | 77/77 | 77/97 | 81/81 | **235/255 (92%)** |
| Final system: halves, checked against the whole page | 77/77 | 76/97 | 81/81 | 234/255 (92%) |

On page 2, the whole-page reading got 58 numbers wrong. 45 of them were read correctly but put in another row. Cutting the page in two fixed all 58.

**Our 32 questions.** 26 have an answer in the documents and 6 do not. "Readable" means that the text given to the model contained every needed value. "Correct and cited" means the right value with the right page.

| System | Readable, scans | Readable, digital | Correct and cited | Refused when it should |
|---|---|---|---|---|
| 1. PDF text, simple search | 1/12 | 11/14 | 7/26 | 6/6 |
| 2. PDF text, combined search | 1/12 | 11/14 | 9/26 | 6/6 |
| 3 and 4. Patram, whole pages or halves (same scores) | 6/12 | 8/14 | 9/26 | 6/6 |
| 5. System 4 with table groups | 8/12 | 12/14 | 13/26 | 6/6 |
| 6. System 5 with combined search | 8/12 | 12/14 | 12/26 | 6/6 |
| 7. Improved system | **11/12** | **12/14** | **18/26** | 6/6 |

System 7 was designed after reading the mistakes of systems 1 to 6 on these same questions, so FinanceBench is its fair test. It adds three things: every table row is also indexed on its own, a refusal leads to a second look at the best three pages one by one, and the citation check accepts a rebuilt table row if that row is really printed. The new check alone would lift system 5 from 13 to 15 and system 6 from 12 to 13.

Without Patram, better search did not help on scans. Patram's text holds the needed values for all 26 questions, but reading alone is not enough: with ordinary chunks (systems 3 and 4) it did worse than PDF text on digital pages. It needed chunks that keep tables whole.

**Public benchmark.** 27 questions from FinanceBench: every "metrics-generated" question whose evidence is on one page. All are on digital pages. Each system searches the same 79 pages, so these scores cannot be compared with published ones.

| System | Readable | Correct and cited |
|---|---|---|
| 1. PDF text, simple search | 24/27 | 3/27 |
| 2. PDF text, combined search | 20/27 | 3/27 |
| 4. Patram, halves | 19/27 | 2/27 |
| 5. System 4 with table groups | **27/27** | 1/27 |
| 7. Improved system | 17/27 | **4/27** |

Answering was the weak step. System 5 put every needed value in front of Patram for all 27 questions, and Patram still replied "not found" to 17. Of the 13 questions that need a calculation, no system got more than one right. System 7 scored highest, but 4 against 3 is one question, so it is not a real lead. Three of its 4 right answers came from the second look, which partly made up for its weaker search.

## What failed

- **Skipped tables.** All 20 errors in the halves reading have one cause: on page 3, Patram left out two whole sections and gave no sign of it. Halves are now checked against the whole page. The check rejected page 3, but the whole-page reading used instead has 21 errors of its own.
- **Charts.** On one chart without printed values, Patram invented table rows and repeated them until it was stopped.
- **Our search improvements did not carry over.** On FinanceBench, adding keyword search to system 5 cut the readable questions from 27 to 18, and the row index of system 7 gave 17. Both had looked equal or better on our own questions. We did not tune on the benchmark.
- **Speed.** Patram took 3 to 7.5 minutes for each of these dense pages on two free T4 GPUs.
- **A real quote can still be the wrong answer.** System 7 gave two wrong answers, while system 5 gave none. Asked for the standalone Yes Bank profit from page 1, it gave the consolidated one, ₹3,026.57 crore, with a genuine quote. Our check proves that a quote is on the page, not that it answers the question.

## Limits

The reading test covers three pages of one document, and 32 questions is a small set: one question is 3 to 4 percentage points. The questions, labels and code were made with an AI assistant. We checked 10 of the 26 expected answers by hand against the PDF pages, and all 10 were correct.

## Next steps

1. Read tables with shaded cells column by column, because some of their values still land in the wrong column.
2. Test filings from more banks, more Hindi questions, and documents printed in Hindi.
3. Read a page only when a question needs it, to cut the GPU time.
