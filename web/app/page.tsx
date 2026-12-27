"use client";

import { MotionConfig, motion } from "motion/react";
import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import Answer, { sourcesTitle } from "./Answer";
import Icon from "./Icon";
import Library from "./Library";
import Marks from "./Marks";
import Viewer from "./Viewer";
import { type OpenPage, type Result, type Status, byPage, call, hindi, imageUrl } from "./api";

const rise = {
  initial: { opacity: 0, y: 12 },
  animate: { opacity: 1, y: 0 },
  transition: { duration: 0.3, ease: "easeOut" },
} as const;

const isWide = () => window.matchMedia("(min-width: 1024px)").matches;
const inAddress = () => new URLSearchParams(window.location.search).get("q") ?? "";

export default function Home() {
  const [status, setStatus] = useState<Status | null>(null);
  const [text, setText] = useState("");
  const [asked, setAsked] = useState<Result["question"] | null>(null); // the question being answered now
  const [seconds, setSeconds] = useState(0);
  const [result, setResult] = useState<Result | null>(null);
  const [earlier, setEarlier] = useState<Result[]>([]);
  const [open, setOpen] = useState<OpenPage | null>(null);
  const [error, setError] = useState("");
  const known = useRef(new Map<string, Result>());
  const turn = useRef(0);
  const returnTo = useRef<HTMLElement | null>(null);
  const working = Boolean(asked || result || open || error);

  const show = useCallback((answer: Result) => {
    setResult(answer);
    // On a wide screen there is room for the proof right away. On a phone it would hide the answer.
    setOpen(answer.citations.length && isWide() ? byPage(answer.citations)[0] : null);
  }, []);

  const home = useCallback(() => {
    turn.current += 1;
    setAsked(null);
    setResult(null);
    setOpen(null);
    setError("");
    setText("");
  }, []);

  const ask = useCallback(async (wanted: string, remember = true) => {
    const question = wanted.trim();
    if (question.length < 3) return;
    const mine = ++turn.current;
    if (remember && inAddress() !== question) window.history.pushState(null, "", `?q=${encodeURIComponent(question)}`);
    setText("");
    setError("");
    const before = known.current.get(question);
    if (before) {
      setAsked(null);
      return show(before);
    }
    setResult(null);
    setOpen(null);
    setAsked(question);
    try {
      const answer = await call<Result>("/api/ask", { question });
      known.current.set(question, answer);
      setEarlier([...known.current.values()].reverse());
      if (mine === turn.current) show(answer);
    } catch {
      if (mine !== turn.current) return;
      setText(question);
      setError("The question could not be answered. Check that the API is running, then ask again.");
    } finally {
      if (mine === turn.current) setAsked(null);
    }
  }, [show]);

  // The question is in the address, so Back works and an answer can be bookmarked.
  useEffect(() => {
    const follow = () => (inAddress() ? ask(inAddress(), false) : home());
    call<Status>("/api/status").then(setStatus).catch(() => setError("The API is not running. Start it, then reload this page."));
    if (inAddress()) follow();
    window.addEventListener("popstate", follow);
    return () => window.removeEventListener("popstate", follow);
  }, [ask, home]);

  useEffect(() => {
    if (!asked) return;
    const started = Date.now();
    setSeconds(0);
    const timer = setInterval(() => setSeconds(Math.round((Date.now() - started) / 1000)), 1000);
    return () => clearInterval(timer);
  }, [asked]);

  function openPage(page: OpenPage) {
    if (!open) returnTo.current = document.activeElement as HTMLElement;
    setOpen(page);
  }

  const closePage = useCallback(() => {
    setOpen(null);
    requestAnimationFrame(() => returnTo.current?.focus());
  }, []);

  useEffect(() => {
    if (!open) return;
    const escape = (event: KeyboardEvent) => event.key === "Escape" && closePage();
    window.addEventListener("keydown", escape);
    return () => window.removeEventListener("keydown", escape);
  }, [open, closePage]);

  function goHome() {
    if (inAddress()) window.history.pushState(null, "", window.location.pathname);
    home();
  }

  const submit = (event: FormEvent) => {
    event.preventDefault();
    ask(text);
  };

  const openDoc = open && status?.documents.find((doc) => doc.doc_id === open.doc_id);
  const cited = result ? byPage(result.citations) : [];
  const others = earlier.filter((answer) => answer !== result);
  const cover = !working && status?.cover;

  return (
    <MotionConfig reducedMotion="user">
      <div className={working ? "flex min-h-dvh flex-col lg:h-dvh" : ""}>
        <header className="on-cover relative overflow-hidden bg-cover text-white">
          <div className={working
            ? "flex flex-col gap-3 px-4 py-3 md:flex-row md:items-center md:gap-8 md:px-6"
            : "mx-auto grid max-w-7xl gap-x-12 px-4 pb-16 pt-6 md:px-10 lg:min-h-[41rem] lg:grid-cols-2 lg:grid-rows-[auto_1fr]"}
          >
            <button onClick={goHome} className="self-start justify-self-start font-display text-2xl leading-none md:self-center md:text-3xl lg:col-span-2" aria-label="PramaanPage, start page">
              PramaanPage
            </button>
            <div className={working ? "min-w-0 flex-1" : "flex min-w-0 flex-col justify-center pt-12 lg:pt-0"}>
              {!working && (
                <motion.div {...rise}>
                  <h1 className="text-balance font-display text-5xl leading-[1.05] md:text-6xl xl:text-7xl xl:leading-[1.05]">
                    Every answer shows its page
                  </h1>
                  <p className="mb-8 mt-5 max-w-lg text-pretty text-lg leading-relaxed md:text-xl md:leading-relaxed">
                    Ask about filings from SBI, NSE, SEBI, RBI and the Ministry of Finance. You get the figure, and the
                    exact row it was read from.
                  </p>
                </motion.div>
              )}
              <form onSubmit={submit} role="search" className="flex items-end gap-2 rounded-lg bg-white p-1.5 text-ink focus-within:ring-3 focus-within:ring-thread">
                <label htmlFor="question" className="sr-only">Your question, in English or Hindi</label>
                <textarea
                  id="question"
                  rows={1}
                  value={text}
                  lang={hindi(text)}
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
                  placeholder={working ? "Ask another question" : "Ask in English or Hindi"}
                  className={`field-sizing-content max-h-32 min-w-0 flex-1 resize-none bg-transparent px-3 text-lg leading-7 outline-none placeholder:text-muted ${working ? "py-1.5" : "py-2.5"}`}
                />
                <button
                  disabled={asked !== null || text.trim().length < 3}
                  className={`flex items-center gap-2 rounded-md bg-thread px-4 text-lg font-semibold hover:brightness-95 disabled:bg-desk disabled:text-muted ${working ? "h-10" : "h-12 md:px-6"}`}
                >
                  <Icon name="search" />Ask
                </button>
              </form>
              {!working && status && !status.live && (
                <p className="mt-4 max-w-lg leading-snug text-white/85">
                  Patram isn&apos;t running here. The questions below open answers it gave earlier. Any other question shows
                  the closest pages.
                </p>
              )}
            </div>
            {cover && <Cover answer={cover} onAsk={() => ask(cover.question)} />}
          </div>
          {!working && <Stitches />}
        </header>

        {!working && status && (
          <main>
            <section aria-labelledby="examples" className="mx-auto max-w-7xl px-4 py-14 md:px-10">
              <h2 id="examples" className="font-display text-3xl md:text-4xl">Try a question</h2>
              <ul className="mt-6 grid gap-4 md:grid-cols-2">
                {status.examples.map((example) => (
                  <li key={example.question}>
                    <button
                      onClick={() => ask(example.question)}
                      className="group flex h-full w-full items-center justify-between gap-4 rounded-lg border border-line p-5 text-left transition-colors hover:border-cover hover:bg-cover hover:text-white"
                    >
                      <span>
                        <span lang={hindi(example.question)} className="block text-lg font-semibold leading-snug">{example.question}</span>
                        <span className="mt-1 block text-muted group-hover:text-white/85">{example.note}</span>
                      </span>
                      <Icon name="right" />
                    </button>
                  </li>
                ))}
              </ul>
            </section>
            <Library documents={status.documents} onOpen={openPage} />
          </main>
        )}

        {working && (
          <main className="min-h-0 flex-1 lg:grid lg:grid-cols-[minmax(24rem,5fr)_minmax(0,8fr)] lg:grid-rows-[minmax(0,1fr)]">
            <div className="flex flex-col gap-10 px-4 py-6 md:px-6 lg:overflow-y-auto lg:py-8">
              <div aria-live="polite" className="empty:hidden">
                {asked && (
                  <motion.div {...rise}>
                    <p lang={hindi(asked)} className="text-muted">{asked}</p>
                    <p className="mt-2 text-2xl font-semibold leading-snug">
                      {status?.live ? "Patram is reading the closest pages" : "Searching the pages"}
                      {seconds > 1 && <span className="font-normal text-muted tabular-nums"> {seconds} s</span>}
                    </p>
                  </motion.div>
                )}
                {error && <p role="alert" className="rounded-md border-2 border-ink p-4 text-lg">{error}</p>}
                {result && <motion.div key={result.question} {...rise}><Answer result={result} open={open} onOpen={openPage} /></motion.div>}
              </div>
              {!asked && !result && open && status && (
                <nav aria-label="Documents">
                  <h2 className="text-xl font-semibold">Documents</h2>
                  <ul className="mt-3 flex flex-col">
                    {status.documents.map((doc) => (
                      <li key={doc.doc_id}>
                        <button
                          onClick={() => openPage({ doc_id: doc.doc_id, page_num: doc.pages[0], label: doc.label })}
                          aria-current={doc.doc_id === open.doc_id}
                          className="w-full rounded-md px-3 py-2 text-left leading-snug hover:bg-desk aria-[current=true]:bg-cover aria-[current=true]:text-white"
                        >
                          {doc.title}
                        </button>
                      </li>
                    ))}
                  </ul>
                </nav>
              )}
              {!asked && others.length > 0 && (
                <QuestionList title="Asked earlier" questions={others.map((answer) => answer.question)} onAsk={ask} />
              )}
              {!asked && result && status && (
                <QuestionList
                  title="Try another"
                  questions={status.examples.map((example) => example.question).filter((question) => !known.current.has(question))}
                  onAsk={ask}
                />
              )}
            </div>
            <aside className={`min-h-0 bg-desk lg:block lg:border-l lg:border-line ${open ? "max-lg:fixed max-lg:inset-0 max-lg:z-10" : "max-lg:hidden"}`}>
              {open && openDoc ? (
                <Viewer
                  key={`${open.doc_id}-${open.page_num}-${result?.question ?? ""}`}
                  page={open}
                  doc={openDoc}
                  cited={cited}
                  onOpen={setOpen}
                  onClose={closePage}
                />
              ) : (
                result && <Checked result={result} onOpen={openPage} />
              )}
            </aside>
          </main>
        )}
      </div>
    </MotionConfig>
  );
}

/** A real answer on the cover, already marked on its page. */
function Cover({ answer, onAsk }: { answer: Result; onAsk: () => void }) {
  const [ratio, setRatio] = useState(0);
  const page = byPage(answer.citations)[0];
  return (
    <motion.button
      onClick={onAsk}
      className="group relative hidden self-center text-left lg:block"
      initial={{ opacity: 0, x: 40 }}
      animate={{ opacity: ratio ? 1 : 0, x: ratio ? 0 : 40 }}
      transition={{ duration: 0.5, ease: "easeOut" }}
    >
      <span className="relative block w-[56vw] max-w-[50rem] bg-white shadow-xl">
        <img
          src={imageUrl(page, 1600)}
          alt=""
          className="block w-full"
          ref={(image) => { if (image?.complete && image.naturalWidth && !ratio) setRatio(image.naturalHeight / image.naturalWidth); }}
          onLoad={(event) => setRatio(event.currentTarget.naturalHeight / event.currentTarget.naturalWidth)}
        />
        {ratio > 0 && <Marks boxes={page.boxes} figures={page.figure_boxes} ratio={ratio} delay={0.7} circleDelay={1.3} />}
      </span>
      <span className="absolute -bottom-6 -left-8 block max-w-sm rounded-md bg-white p-4 text-ink shadow-xl">
        <span className="block leading-snug">{answer.question}</span>
        <span className="mt-1 block font-semibold text-cover group-hover:underline">[{page.label} | Page {page.page_num}]</span>
      </span>
    </motion.button>
  );
}

/** The running stitch along the edge of a bahi-khata cover. */
function Stitches() {
  return (
    <svg aria-hidden className="absolute inset-x-0 bottom-3 h-3 w-full stroke-thread stroke-2">
      <line x1="0" x2="100%" y1="2" y2="2" strokeDasharray="14 9" strokeLinecap="round" />
      <line x1="11" x2="100%" y1="9" y2="9" strokeDasharray="14 9" strokeLinecap="round" />
    </svg>
  );
}

function QuestionList({ title, questions, onAsk }: { title: string; questions: string[]; onAsk: (question: string) => void }) {
  if (!questions.length) return null;
  return (
    <section>
      <h2 className="font-semibold">{title}</h2>
      <ul className="mt-1 divide-y divide-line border-y border-line">
        {questions.map((question) => (
          <li key={question}>
            <button lang={hindi(question)} onClick={() => onAsk(question)} className="w-full py-3 text-left leading-snug hover:text-cover hover:underline">
              {question}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** When there is no proof to show, the pages that were searched. */
function Checked({ result, onOpen }: { result: Result; onOpen: (page: OpenPage) => void }) {
  return (
    <div className="h-full overflow-y-auto p-8">
      <h2 className="mb-5 text-xl font-semibold">{sourcesTitle(result)}</h2>
      <ul className="grid grid-cols-2 gap-6 xl:grid-cols-3">
        {result.sources.map((page) => (
          <li key={`${page.doc_id}${page.page_num}`}>
            <button onClick={() => onOpen(page)} className="group block w-full text-left">
              <img src={imageUrl(page, 500)} alt="" className="w-full bg-white shadow-md" />
              <span className="mt-2 block font-semibold group-hover:underline">{page.label}, page {page.page_num}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
