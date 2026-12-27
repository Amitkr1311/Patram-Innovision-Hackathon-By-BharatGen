# Video script (limit 3:00, target 2:50)

Speak at a normal pace.

| Time | On screen | Say |
|---|---|---|
| 0:00 | SBI results PDF, page 6. Select the sentence with the Yes Bank profit, copy it, and paste it into Notepad. | State Bank of India made four thousand, five hundred crore rupees on its Yes Bank shares. Now copy that sentence. It says seventy-four thousand crore. The page is a scan, and its hidden text reads the rupee sign as a seven. Many search tools read only this text. |
| 0:20 | The PramaanPage start page. Scroll slowly down to the documents. | This is PramaanPage. Pramaan means proof. It answers questions about fifteen Indian financial documents, and it shows you the page behind every answer. It reads the pages with Patram 1.5. |
| 0:33 | Ask: "What were SBI's consolidated deposits as on March 31, 2026?" The page opens, moves to the Deposits row and circles the number. | Let's ask for one number from a scanned table. SBI's consolidated deposits: sixty lakh, forty-three thousand crore rupees. And here is the row, on the page. You don't have to trust the answer. You can check it. With ordinary PDF text, the same question gets no answer. |
| 0:53 | Click the Hindi example about the dividend. The marked sentence shows on the scan. | You can ask in Hindi too. What dividend did State Bank declare? Seventeen rupees thirty-five per share, from another scanned page. |
| 1:07 | Click the HDFC Bank example. "Not found in the documents." | And if the answer isn't there, it says so. HDFC Bank is not in these documents, so it doesn't guess. |
| 1:18 | SBI page 2, whole. Then the same page cut into two halves. Then the reading table from the write-up. | The hard part was the tables. When Patram reads this whole page at once, many numbers land in the wrong row. So we cut the page in two. On three test pages, correct numbers went from sixty-nine percent to ninety-two. |
| 1:42 | The two lines "Readable, scans" and "Readable, digital" from the evaluation. | Does it matter? With normal PDF text, the value we needed was readable for eleven of fourteen questions on digital pages. On scans, one of twelve. With our full system: eleven of twelve. |
| 2:00 | Terminal: `python -m eval.run_eval`, then the answers table. | One command prints all our results, without a GPU. The full system gets eighteen of twenty-six right with the right page. The simple baseline gets seven. On part of FinanceBench, a public benchmark, no system got more than four of twenty-seven right, even the one whose search found every number. So answering, not reading, is the next problem. |
| 2:22 | The saved Yes Bank answer, then SBI page 3 at Segment Assets. | It isn't perfect. Remember the Yes Bank profit? Our system gave the figure for the whole group, not for the bank alone. The quote is real, but it answers a different question. And Patram once skipped two whole sections of a table, so now we compare two readings to catch that. |
| 2:38 | The answer with the yellow row again. Then the GitHub link. | PramaanPage: every answer, with its page. Thank you. |

## Before recording

- Ask all three demo questions once first. Their saved answers were checked against the pages on 27 December. Never record an answer that Patram did not give.
- Practise the copy and paste in the first scene. The figure should paste as `74,593.22`.
- Browser window 1440 × 900, zoom 100%, notifications off.
- Say that the answers were saved from an earlier GPU run if you show the app without a live model.
