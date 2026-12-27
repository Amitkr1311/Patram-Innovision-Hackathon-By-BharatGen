"use client";

import { MotionConfig, motion } from "motion/react";
import { type FormEvent, useEffect, useRef, useState } from "react";
import Viewer from "./Viewer";
import { type Box, type Citation, type PageRef, type Result, type Status, call } from "./api";

type OpenPage = PageRef & { boxes?: Box[] };

const rise = {
  initial: { opacity: 0, y: 12 },
  animate: { opacity: 1, y: 0 },
  transition: { duration: 0.25, ease: "easeOut" },
} as const;

const same = (a: PageRef | null, b: PageRef) => a?.doc_id === b.doc_id && a.page_num === b.page_num;

/** One badge per page, with the highlights of every quote from that page. */
function byPage(citations: Citation[]): OpenPage[] {
  const pages: OpenPage[] = [];
  for (const { doc_id, page_num, label, boxes } of citations) {
    const known = pages.find((page) => same(page, { doc_id, page_num, label }));
    if (known) known.boxes = [...(known.boxes ?? []), ...boxes];
    else pages.push({ doc_id, page_num, label, boxes });
  }
  return pages;
}

export default function Home() {
  const [status, setStatus] = useState<Status | null>(null);
  const [text, setText] = useState("");
  const [result, setResult] = useState<Result | null>(null);
  const [open, setOpen] = useState<OpenPage | null>(null);
  const [error, setError] = useState("");
  const [asked, setAsked] = useState<string | null>(null);
  const [seconds, setSeconds] = useState(0);
  const viewer = useRef<HTMLDivElement>(null);

  useEffect(() => {
    call<Status>("/api/status").then(setStatus).catch(() => setError("The API is not running. Start it, then reload this page."));
  }, []);

  useEffect(() => {
    if (!asked) return;
    const started = Date.now();
    setSeconds(0);
    const timer = setInterval(() => setSeconds(Math.round((Date.now() - started) / 1000)), 1000);
    return () => clearInterval(timer);
  }, [asked]);

  async function ask(question: string) {
    if (asked || question.trim().length < 3) return;
    setText(question);
    setAsked(question);
    setError("");
    setResult(null);
    setOpen(null);
    try {
      const answer = await call<Result>("/api/ask", { question });
      setResult(answer);
      // On a wide screen there is room for the proof right away. On a phone it would hide the answer.
      if (answer.citations.length && window.matchMedia("(min-width: 1024px)").matches) setOpen(byPage(answer.citations)[0]);
    } catch {
      setError("The question could not be answered. Check that the API is running, then ask again.");
    } finally {
      setAsked(null);
    }
  }

  function show(page: OpenPage) {
    setOpen(page);
    if (!window.matchMedia("(min-width: 1024px)").matches)
      requestAnimationFrame(() => viewer.current?.scrollIntoView({ block: "start" }));
  }

  const submit = (event: FormEvent) => {
    event.preventDefault();
    ask(text);
  };

  const badge = (page: OpenPage) => (
    <button
      key={`${page.doc_id}-${page.page_num}`}
      onClick={() => show(page)}
      aria-pressed={same(open, page)}
      className="min-h-10 rounded-md border border-ledger/40 bg-white px-3 text-left text-sm font-semibold text-ledger-dark hover:border-ledger aria-pressed:border-ink aria-pressed:bg-marker aria-pressed:text-ink"
    >
      [{page.label} | Page {page.page_num}]
    </button>
  );

  const openDoc = open && status?.documents.find((doc) => doc.doc_id === open.doc_id);

  return (
    <MotionConfig reducedMotion="user">
      <div className="lg:grid lg:h-dvh lg:grid-cols-[minmax(24rem,5fr)_7fr]">
        <main className="flex flex-col gap-8 px-4 py-6 md:px-8 lg:overflow-y-auto lg:py-10">
          <header>
            <h1 className="text-3xl font-semibold leading-tight md:text-4xl">Page Proof</h1>
            <p className="mt-2 max-w-prose text-lg leading-snug text-muted">
              Ask {status ? `${status.documents.length} Indian financial documents` : "Indian financial documents"} a
              question. Every answer opens the page it came from.
            </p>
          </header>

          <section aria-label="Ask a question">
            <form onSubmit={submit} className="flex flex-col gap-2 sm:flex-row">
              <label htmlFor="question" className="sr-only">Your question, in English or Hindi</label>
              <textarea
                id="question"
                rows={1}
                value={text}
                onChange={(event) => setText(event.target.value.replace(/\n/g, " "))}
                onKeyDown={(event) => {
                  // isComposing: Enter also confirms a word while typing Hindi.
                  if (event.key === "Enter" && !event.nativeEvent.isComposing) {
                    event.preventDefault();
                    ask(text);
                  }
                }}
                maxLength={500}
                autoComplete="off"
                placeholder="Ask in English or Hindi"
                className="field-sizing-content min-h-12 min-w-0 flex-1 resize-none rounded-md border border-muted bg-white px-4 py-2 text-lg leading-7 placeholder:text-muted"
              />
              <button
                disabled={asked !== null || text.trim().length < 3}
                className="h-12 rounded-md bg-ledger px-6 text-lg font-semibold text-white hover:bg-ledger-dark disabled:opacity-50"
              >
                Ask
              </button>
            </form>
            {status && !status.live && (
              <p className="mt-3 text-sm text-muted">
                Patram is not connected. The examples show its saved answers when there are any. Other questions show the
                closest pages.
              </p>
            )}
          </section>

          <div aria-live="polite" className="empty:hidden">
            {asked && (
              <motion.p {...rise} className="text-lg">
                {status?.live ? "Patram is reading the closest pages" : "Searching the pages"}
                {seconds > 1 && <span className="text-muted tabular-nums"> · {seconds} s</span>}
              </motion.p>
            )}
            {error && <p role="alert" className="rounded-md border border-red-800 bg-white p-4 text-red-900">{error}</p>}
            {result && (
              <motion.article {...rise} className="flex flex-col gap-4">
                {result.mode === "search" ? (
                  <p className="text-lg leading-relaxed">No answer without Patram. These pages match your question best:</p>
                ) : (
                  <p className="text-2xl font-semibold leading-snug">{result.answer}</p>
                )}
                {result.found ? (
                  <>
                    <div className="flex flex-wrap gap-2">{byPage(result.citations).map(badge)}</div>
                    {!result.numbers_checked && (
                      <p className="rounded-md border border-amber-700 bg-white p-3 text-amber-950">
                        A number in this answer is not printed on the cited pages. It may be a calculation, so check it.
                      </p>
                    )}
                    <ul className="flex flex-col gap-3">
                      {result.citations.map((citation) => (
                        <li key={`${citation.doc_id}${citation.page_num}${citation.quote}`}>
                          <blockquote className="border-l-4 border-marker pl-3 leading-relaxed text-muted">{tidy(citation.quote)}</blockquote>
                        </li>
                      ))}
                    </ul>
                  </>
                ) : (
                  <>
                    {result.mode !== "search" && <p className="text-muted">These pages were checked:</p>}
                    <div className="flex flex-wrap gap-2">{result.sources.map(badge)}</div>
                  </>
                )}
              </motion.article>
            )}
          </div>

          {status && (
            <section aria-labelledby="examples">
              <h2 id="examples" className="font-semibold">Try one of these</h2>
              <ul className="mt-1 divide-y divide-line border-y border-line">
                {status.examples.map((example) => (
                  <li key={example}>
                    <button
                      onClick={() => ask(example)}
                      disabled={asked !== null}
                      className="w-full py-3 text-left leading-snug text-ledger-dark hover:underline"
                    >
                      {example}
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </main>

        <aside ref={viewer} className="border-line max-lg:border-t lg:h-dvh lg:min-h-0 lg:border-l">
            {open && openDoc ? (
              <div className="h-[85dvh] lg:h-full">
                <Viewer
                  key={`${open.doc_id}-${open.page_num}-${result?.question ?? ""}`}
                  page={open}
                  doc={openDoc}
                  onOpen={setOpen}
                  onClose={() => setOpen(null)}
                />
              </div>
            ) : (
              status && (
                <section aria-labelledby="library" className="h-full bg-white px-4 py-6 md:px-8 lg:overflow-y-auto lg:py-10">
                  <h2 id="library" className="text-xl font-semibold">Documents you can ask about</h2>
                  <ul className="mt-3 divide-y divide-line">
                    {status.documents.map((doc) => (
                      <li key={doc.doc_id}>
                        <button
                          onClick={() => show({ doc_id: doc.doc_id, page_num: doc.pages[0], label: doc.label })}
                          className="flex w-full items-baseline justify-between gap-6 py-3 text-left hover:text-ledger"
                        >
                          <span className="leading-snug">{doc.title}</span>
                          <span className="shrink-0 text-sm tabular-nums text-muted">
                            {doc.pages.length} {doc.pages.length === 1 ? "page" : "pages"}
                          </span>
                        </button>
                      </li>
                    ))}
                  </ul>
                </section>
              )
            )}
        </aside>
      </div>
    </MotionConfig>
  );
}

/** A quoted table row reads better without its Markdown bars. */
function tidy(quote: string) {
  return quote.replace(/^\s*\|\s*|\s*\|\s*$/g, "").replace(/\s*\|\s*/g, " · ");
}
