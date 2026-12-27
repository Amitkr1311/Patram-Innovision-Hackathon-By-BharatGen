# Video script (limit 3:00, target 2:50)

Speak at a normal pace. Text in **[GAP]** needs the final results.

| Time | On screen | Say |
|---|---|---|
| 0:00 | SBI results PDF, page 6. Select the sentence with the Yes Bank profit, copy it, and paste it into Notepad. | State Bank of India made four thousand, five hundred crore rupees on its Yes Bank shares. Now copy that sentence. It says seventy-four thousand crore. The page is a scan, and its hidden text reads the rupee sign as a seven. Many search tools read only this text. |
| 0:20 | The Page Proof start page, with the list of documents. | This is Page Proof. It answers questions about fifteen Indian financial documents, and it shows you the page behind every answer. It reads the pages with Patram 1.5. |
| 0:33 | Ask: "In its standalone results, how much profit did SBI book on the sale of part of its Yes Bank stake in September 2025?" The page opens. **[GAP: the full system refused this question in the first run. Use it only if a later run answers it, otherwise choose another question]** | Let's ask it the same thing. Four thousand, five hundred and ninety-three crore rupees. And here is the page. You don't have to trust the answer. You can check it. |
| 0:53 | Click the Hindi example. | It works in Hindi too. How much digital rupee was in circulation? The source is in English, the answer is in Hindi: seven hundred and seventy-one crore. |
| 1:07 | Click the HDFC Bank example. "Not found in the documents." | And if the answer isn't there, it says so. HDFC Bank is not in these documents, so it doesn't guess. |
| 1:18 | SBI page 2, whole. Then the same page cut into two halves. Then the reading table from the write-up. | The hard part was the tables. When Patram reads this whole page at once, many numbers land in the wrong row. So we cut the page in two. On three test pages, correct numbers went from sixty-nine percent to ninety-two. |
| 1:42 | The two lines "Readable, scans" and "Readable, digital" from the evaluation. | Does it matter? With normal PDF text, the value we needed was readable for eleven of fourteen questions on digital pages. On scans, one of twelve. With our full system: eight of twelve. |
| 2:00 | Terminal: `python -m eval.run_eval`, then the answers table. | One command prints all our results, without a GPU. The full system gets **[GAP: n]** of twenty-six right with the right page. The simple baseline gets seven. We also ran part of FinanceBench, a public benchmark: **[GAP: one sentence]**. |
| 2:22 | SBI page 3, first Segment Assets, then the shaded cells beside Insurance Business. | It isn't perfect. On this page, Patram once skipped two whole sections without telling us. Now we compare two readings to catch that. And next to shaded cells, some values still land in the wrong column. |
| 2:38 | The answer with the yellow row again. Then the GitHub link. | Page Proof: every answer, with its page. Thank you. |

## Before recording

- Ask all three demo questions and check that Patram's saved answers are right. If one is wrong, choose another question from `eval/questions.json`. Never record an answer that Patram did not give.
- Practise the copy and paste in the first scene. The figure should paste as `74,593.22`.
- Browser window 1440 × 900, zoom 100%, notifications off.
- Say that the answers were saved from an earlier GPU run if you show the app without a live model.
