"use client";

import { type AnimationPlaybackControls, animate, useReducedMotion } from "motion/react";
import { type PointerEvent, useEffect, useRef, useState } from "react";
import Icon from "./Icon";
import Marks from "./Marks";
import { type Doc, type OpenPage, imageUrl } from "./api";

type Props = { page: OpenPage; doc: Doc; cited: OpenPage[]; onOpen: (page: OpenPage) => void; onClose: () => void };
type View = { width: number; x: number; y: number };

const PAD = 24;
const control =
  "grid size-10 place-items-center md:size-11 rounded-md text-ink hover:bg-desk disabled:opacity-35 disabled:hover:bg-transparent";

export default function Viewer({ page, doc, cited, onOpen, onClose }: Props) {
  const [state, setState] = useState<"loading" | "ready" | "failed">("loading");
  const [ratio, setRatio] = useState(1.414); // height of the page for a width of 1
  const frame = useRef<HTMLDivElement>(null);
  const sheet = useRef<HTMLDivElement>(null);
  const image = useRef<HTMLImageElement>(null);
  const close = useRef<HTMLButtonElement>(null);
  const moving = useRef<AnimationPlaybackControls>(null);
  const drag = useRef<{ x: number; y: number } | null>(null);
  const calm = useReducedMotion();
  const boxes = page.boxes ?? [];
  const figures = page.figure_boxes ?? [];
  const place = doc.pages.indexOf(page.page_num);

  // An image from the cache can finish before React listens for its load event.
  useEffect(() => {
    if (image.current?.complete && image.current.naturalWidth) loaded();
    if (window.matchMedia("(max-width: 1023px)").matches) close.current?.focus();
    return () => moving.current?.stop();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  function loaded() {
    setRatio(image.current!.naturalHeight / image.current!.naturalWidth);
    setState("ready");
  }

  /** Put the point (x, y) of the page in the middle of the frame, with the page this wide. */
  function put({ width, x, y }: View) {
    const [box, paper] = [frame.current, sheet.current];
    if (!box || !paper) return;
    paper.style.width = `${width}px`;
    box.scrollLeft = paper.offsetLeft + x * width - box.clientWidth / 2;
    box.scrollTop = paper.offsetTop + y * width * ratio - box.clientHeight / 2;
  }

  function now(): View {
    const [box, paper] = [frame.current!, sheet.current!];
    return {
      width: paper.offsetWidth,
      x: (box.scrollLeft + box.clientWidth / 2 - paper.offsetLeft) / paper.offsetWidth,
      y: (box.scrollTop + box.clientHeight / 2 - paper.offsetTop) / paper.offsetHeight,
    };
  }

  function glide(to: View, seconds = 0.35, delay = 0) {
    moving.current?.stop();
    if (calm) return put(to);
    let from: View | null = null;
    moving.current = animate(0, 1, {
      duration: seconds,
      delay,
      ease: [0.45, 0, 0.15, 1],
      onUpdate: (t) => {
        if (t === 0) return;
        from ??= now();
        const mix = (a: number, b: number) => a + (b - a) * t;
        put({ width: mix(from.width, to.width), x: mix(from.x, to.x), y: mix(from.y, to.y) });
      },
    });
  }

  const wide = () => Math.min(frame.current!.clientWidth - 2 * PAD, 1000);
  const whole = (): View => ({ width: Math.min(wide(), (frame.current!.clientHeight - 2 * PAD) / ratio), x: 0.5, y: 0.5 });

  /** Close enough to read the row, but never so close that its label leaves the screen. */
  function proof(): View {
    const row = boxes[0];
    const target = figures[0] ?? row;
    const readable = 24 / (row.h * ratio);
    const fits = (frame.current!.clientWidth - 2 * PAD) / row.w;
    const small = frame.current!.clientWidth < 640; // on a phone the figure matters more than the whole row
    const width = Math.max(wide(), Math.min(readable, small ? 1100 : fits, 2400));
    const centre = small ? target : row;
    return { width, x: centre.x + centre.w / 2, y: target.y + target.h / 2 };
  }

  // First the whole page, so it is clear where the row is, then the row itself.
  useEffect(() => {
    if (state !== "ready") return;
    if (!boxes.length) return put({ width: wide(), x: 0.5, y: 0 });
    put(whole());
    glide(proof(), 0.9, 0.9);
  }, [state, ratio]); // eslint-disable-line react-hooks/exhaustive-deps

  const zoom = (by: number) => {
    const view = now();
    glide({ ...view, width: Math.min(3200, Math.max(240, view.width * by)) }, 0.2);
  };

  function step(by: number) {
    const page_num = doc.pages[place + by];
    onOpen(cited.find((other) => other.doc_id === doc.doc_id && other.page_num === page_num) ?? { doc_id: doc.doc_id, label: doc.label, page_num });
  }

  function pull(event: PointerEvent) {
    if (!drag.current || !frame.current) return;
    frame.current.scrollBy(drag.current.x - event.clientX, drag.current.y - event.clientY);
    drag.current = { x: event.clientX, y: event.clientY };
  }

  return (
    <section aria-label="Source page" className="flex h-full flex-col bg-desk">
      <header className="flex items-center gap-2 border-b border-line bg-white py-2 pl-4 pr-2 md:pl-6">
        <div className="min-w-0 flex-1">
          <h2 className="truncate font-semibold leading-snug" title={doc.title}>{doc.title}</h2>
          <a
            className="inline-flex items-center gap-1 text-sm text-muted underline underline-offset-2 hover:text-ink"
            href={`${doc.source_url}#page=${page.page_num}`}
            target="_blank"
            rel="noreferrer"
          >
            Original PDF
          </a>
        </div>
        <button ref={close} className={control} onClick={onClose} aria-label="Close the page"><Icon name="close" /></button>
      </header>

      {page.boxes?.length === 0 && (
        <p className="border-b border-line bg-white px-4 py-2 text-sm md:px-6">
          The quote is on this page, but it could not be marked. Please look for it yourself.
        </p>
      )}

      <div
        ref={frame}
        tabIndex={0}
        role="region"
        aria-label={`Page ${page.page_num}`}
        className="relative min-h-0 flex-1 cursor-grab overflow-auto active:cursor-grabbing"
        onPointerDown={(event) => {
          moving.current?.stop();
          if (event.pointerType === "mouse" && event.button === 0) {
            drag.current = { x: event.clientX, y: event.clientY };
            event.currentTarget.setPointerCapture(event.pointerId);
          }
        }}
        onPointerMove={pull}
        onPointerUp={() => (drag.current = null)}
        onPointerCancel={() => (drag.current = null)}
        onWheel={() => moving.current?.stop()}
      >
        {state === "failed" ? (
          <p className="p-8 text-center">This page image could not be loaded. Check that the API is running, then reload.</p>
        ) : (
          <div className="grid min-h-full w-max min-w-full place-items-center p-6">
            <div ref={sheet} className="relative w-[min(80vw,40rem)] bg-white shadow-md" style={{ aspectRatio: `1 / ${ratio}` }}>
              <img
                ref={image}
                draggable={false}
                src={imageUrl(page)}
                alt={`${doc.title}, page ${page.page_num}`}
                className={`block w-full select-none transition-opacity duration-200 ${state === "ready" ? "" : "opacity-0"}`}
                onLoad={loaded}
                onError={() => setState("failed")}
              />
              {state === "ready" && <Marks boxes={boxes} figures={figures} ratio={ratio} delay={0.3} circleDelay={1.8} />}
            </div>
          </div>
        )}
      </div>

      <footer className="flex flex-wrap items-center justify-between gap-x-4 border-t border-line bg-white px-2 py-1 md:px-4">
        <div className="flex items-center">
          <button className={control} disabled={place <= 0} onClick={() => step(-1)} aria-label="Previous page"><Icon name="left" /></button>
          <label className="flex items-center gap-2 px-1">
            <span className="sr-only sm:not-sr-only">Page</span>
            <select
              value={place}
              onChange={(event) => step(Number(event.target.value) - place)}
              className="h-9 rounded-md border border-line bg-white px-2 tabular-nums"
            >
              {doc.pages.map((number, index) => (
                <option key={number} value={index}>
                  {number}{cited.some((other) => other.doc_id === doc.doc_id && other.page_num === number) ? " (cited)" : ""}
                </option>
              ))}
            </select>
          </label>
          <button className={control} disabled={place >= doc.pages.length - 1} onClick={() => step(1)} aria-label="Next page"><Icon name="right" /></button>
        </div>
        <div className="flex items-center">
          {boxes.length > 0 && (
            <button
              onClick={() => glide(proof(), 0.6)}
              className="mr-1 h-9 rounded-md bg-thread px-3 font-semibold hover:brightness-95"
            >
              <span className="max-sm:sr-only">Show the </span>
              <span className="max-sm:capitalize">proof</span>
            </button>
          )}
          <button className={`${control} max-sm:hidden`} onClick={() => glide(whole())} aria-label="Whole page" title="Whole page"><Icon name="whole" /></button>
          <button className={control} onClick={() => zoom(1 / 1.35)} aria-label="Zoom out"><Icon name="minus" /></button>
          <button className={control} onClick={() => zoom(1.35)} aria-label="Zoom in"><Icon name="plus" /></button>
        </div>
      </footer>
    </section>
  );
}
