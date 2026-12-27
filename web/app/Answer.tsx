"use client";

import { useState } from "react";
import Icon from "./Icon";
import { type OpenPage, type Result, byPage, hindi, imageUrl, same } from "./api";

type Props = { result: Result; open: OpenPage | null; onOpen: (page: OpenPage) => void };

export const sourcesTitle = (result: Result) => (result.mode === "search" ? "Closest pages" : "Pages that were checked");

const plain = (figure: string) => figure.replaceAll(",", "");

/** Text with the figures marked that are really in the quoted source. */
function Marked({ text, figures }: { text: string; figures: string[] }) {
  return text.split(/(₹?\s?\d[\d,]*(?:\.\d+)?)/).map((part, index) =>
    index % 2 && figures.includes(plain(part).replace(/^₹?\s?/, "")) ? (
      <mark key={index} className="rounded-xs bg-thread px-1 text-ink">{part}</mark>
    ) : (
      part
    ),
  );
}

/** A quoted table row as a row, anything else as text. */
function Quote({ text, figures }: { text: string; figures: string[] }) {
  // Single letters are only the numbering of the rows.
  const cells = text.split("|").map((cell) => cell.trim()).filter((cell) => cell && !/^[a-z]$/i.test(cell));
  if (cells.length < 3) return <q className="leading-relaxed"><Marked text={text} figures={figures} /></q>;
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 tabular-nums" aria-label="Quoted table row">
      {cells.map((cell, index) => <li key={index}><Marked text={cell} figures={figures} /></li>)}
    </ul>
  );
}

export default function Answer({ result, open, onOpen }: Props) {
  const [copied, setCopied] = useState(false);
  const pages = byPage(result.citations);

  async function copy() {
    const sources = pages.map((page) => `[${page.label} | Page ${page.page_num}]`).join(" ");
    try {
      await navigator.clipboard.writeText(`${result.answer} ${sources}`);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  }

  const row = (page: OpenPage, quotes: string[]) => (
    <li key={`${page.doc_id}${page.page_num}`}>
      <button
        onClick={() => onOpen(page)}
        aria-pressed={same(open, page)}
        className="group flex w-full items-start gap-4 rounded-md border border-line bg-white p-3 text-left hover:border-ink aria-pressed:border-cover aria-pressed:ring-1 aria-pressed:ring-cover"
      >
        <img src={imageUrl(page, 200)} alt="" className="max-h-20 w-16 shrink-0 border border-line object-contain" />
        <span className="flex min-w-0 flex-1 flex-col gap-1">
          <span className="font-semibold text-cover group-hover:underline">[{page.label} | Page {page.page_num}]</span>
          {quotes.map((quote) => <Quote key={quote} text={quote} figures={result.figures} />)}
        </span>
      </button>
    </li>
  );

  return (
    <article className="flex flex-col gap-6">
      <div>
        <h2 lang={hindi(result.question)} className="text-muted">{result.question}</h2>
        <p lang={hindi(result.answer ?? "")} className="mt-2 text-pretty text-2xl font-semibold leading-snug md:text-3xl md:leading-snug">
          {result.answer ? <Marked text={result.answer} figures={result.figures} /> : "These pages match your question best."}
        </p>
        {result.mode === "search" && (
          <p className="mt-2 text-muted">Patram isn&apos;t running here, so it could not write an answer.</p>
        )}
      </div>

      {result.found && (
        <section aria-labelledby="proof" className="flex flex-col gap-3">
          <div className="flex items-center justify-between gap-4">
            <h3 id="proof" className="flex items-center gap-2 font-semibold"><Icon name="check" />Quote found on the page</h3>
            <button onClick={copy} title="Copy the answer with its source" className="flex min-h-10 items-center gap-2 rounded-md px-2 text-sm font-semibold hover:bg-desk">
              <Icon name={copied ? "check" : "copy"} />{copied ? "Copied" : "Copy"}
            </button>
          </div>
          {!result.numbers_checked && (
            <p className="rounded-md bg-thread/40 p-3">
              A number in this answer is not printed on the cited pages. It may be a calculation, so check it.
            </p>
          )}
          <ul className="flex flex-col gap-3">
            {pages.map((page) => row(page, result.citations.filter((citation) => same(page, citation)).map((citation) => citation.quote)))}
          </ul>
        </section>
      )}

      {!result.found && (
        // On a wide screen the same pages fill the space on the right.
        <section aria-labelledby="checked" className="flex flex-col gap-3 lg:hidden">
          <h3 id="checked" className="font-semibold">{sourcesTitle(result)}</h3>
          <ul className="flex flex-col gap-2">{result.sources.map((page) => row(page, []))}</ul>
        </section>
      )}

      {result.mode === "saved" && <p className="text-sm text-muted">Patram 1.5 wrote this answer in an earlier run.</p>}
    </article>
  );
}
