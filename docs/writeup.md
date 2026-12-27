# Page Proof: answers from scanned Indian financial documents, with the page as proof

Patram Innovision Hackathon, Track 2: Read, then retrieve. Code: **[GAP: GitHub link]** · Video: **[GAP: video link]**

## Problem

Indian banks and companies often publish their results as scans. A scan can look perfect and still be useless to a search tool. In State Bank of India's results for 2025-26, SBI reports a profit of ₹4,593.22 crore on its Yes Bank stake. The hidden text behind the scan reads the ₹ sign as a 7. A tool that trusts it answers 74,593.22 crore, and our baseline did exactly that.

Someone who needs a figure from such a filing has two bad choices: search by eye, or trust a tool that may be guessing. Page Proof answers in English or Hindi, shows the page behind every answer, and says "Not found in the documents" when the answer is not there.

**[GAP: main finding in one sentence, with its two numbers, once the final run is scored.]**

## Approach

1. **Read.** Patram 1.5 (7B) turns each page image into Markdown. Pages with dense tables are read a second time, cut into two halves between lines of text. If the halves lose more than 20% of the numbers in the whole-page reading, they are rejected.
2. **Split.** Tables are cut into groups of up to 12 rows. Every group keeps its title, units, column headers and section name.
3. **Search.** Meaning-based search (multilingual-e5-small) and keyword search (BM25) are combined by rank.
4. **Answer.** Patram answers from the pages found, and quotes its source. Code then looks for every quote in the text of those pages. An answer without a confirmed quote becomes "Not found".

The document set has 15 public documents from SBI, NSE, SEBI, RBI and the Ministry of Finance: 184 pages, 57 of them scans.

## Results

Three commands print these numbers, in the order of the tables, without a GPU: `python -m eval.score_parse`, `python -m eval.run_eval`, and `python -m eval.run_eval --root benchmarks/financebench`. Fixed rules do the scoring, not another model.

**Reading tables.** 255 numbers on three scanned SBI pages, each checked for the right row and column.

| How Patram read the page | Page 2 | Page 3 | Page 4 | All |
|---|---|---|---|---|
| Whole page | 19/77 | 76/97 | 80/81 | 175/255 (69%) |
| Two halves | 77/77 | 77/97 | 81/81 | **235/255 (92%)** |
| Final system: halves, checked against the whole page | 77/77 | 76/97 | 81/81 | 234/255 (92%) |

On page 2, the whole-page reading got 58 numbers wrong. 45 of them were read correctly but put in another row. Cutting the page in two fixed all 58. Rewording the prompt did not help (175 again).

**Our 32 questions.** 26 have an answer in the documents and 6 do not. "Readable" means that the text given to the model contained every needed value. "Correct and cited" means the right value with the right page.

| System | Readable, scans | Readable, digital | Correct and cited | Refused when it should |
|---|---|---|---|---|
| 1. PDF text, simple search | 1/12 | 11/14 | 7/26 | 6/6 |
| 2. PDF text, combined search | 1/12 | 11/14 | 9/26 | 6/6 |
| 3. Patram, whole pages | 6/12 | 8/14 | 9/26 | 6/6 |
| 4. Patram, halves | 6/12 | 8/14 | 9/26 | 6/6 |
| 5. System 4 with table groups | 8/12 | 12/14 | 13/26 | 6/6 |
| 6. System 5 with combined search | 8/12 | 12/14 | 12/26 | 6/6 |
| 7. Improved system | **11/12** | **12/14** | **[GAP]** | **[GAP]** |

System 7 was designed after reading the mistakes of systems 1 to 6 on these same questions, so FinanceBench is its fair test. It adds three things: every table row is also indexed on its own, a refusal leads to a second look at the best three pages one by one, and the citation check accepts a rebuilt table row if that row is really printed. The new check alone would lift system 5 from 13 to 15 and system 6 from 12 to 13.

Without Patram, better search did not help on scans. Patram's text holds the needed values for all 26 questions, but reading alone is not enough: with ordinary chunks (systems 3 and 4) it did worse than PDF text on digital pages. It needed chunks that keep tables whole. "Readable" does not check that a number is in the right row.

**Public benchmark.** 27 questions from FinanceBench: every "metrics-generated" question whose evidence is on one page. All are on digital pages. Each system searches the same 79 pages, so these scores cannot be compared with published ones.

| System | Readable | Correct and cited |
|---|---|---|
| 1. PDF text, simple search | 24/27 | **[GAP]** |
| 2. PDF text, combined search | 20/27 | **[GAP]** |
| 5. Patram with table groups | **[GAP]** | **[GAP]** |
| 7. Improved system | **[GAP]** | **[GAP]** |

## What failed

- **Skipped tables.** All 20 errors in the halves reading have one cause: on page 3, Patram left out two whole sections, Segment Assets and Segment Liabilities, and gave no sign of it. Every number it did read was right. This is why halves are now checked against the whole page. In the final run the check rejected page 3, so nothing is skipped there, but the whole-page reading has 21 errors of its own, mostly misread digits.
- **Charts.** On one chart without printed values, Patram turned the axis labels into invented table rows and repeated them until it was stopped.
- **Shaded cells.** On the same page, some consolidated values next to shaded cells land in standalone columns. Our labels cover only the standalone columns there, so the scores above do not count this.
- **Combined search is not always better.** On FinanceBench it did worse than simple search (20 against 24). We did not tune it on the benchmark.
- **Re-ranking did not help.** A second model that re-sorted the search results gave no more readable values (20 of 26 before and after), so we dropped it.
- **Speed.** Patram took 3 to 7.5 minutes for each of these dense pages on two free T4 GPUs.
- **[GAP: the most common kind of wrong answer in the final run, with one example.]**

## Limits

The reading test covers three pages of one document, and 32 questions is a small set: one question is 3 to 4 percentage points. The questions, labels and code were made with an AI assistant. **[GAP: number checked by hand]** labels were checked by hand against the pages.

## Next steps

1. Read shaded tables column by column, and test on filings from more banks.
2. Test more Hindi questions, and documents printed in Hindi.
3. Read a page only when a question needs it, to cut the GPU time.
