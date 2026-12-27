"use client";

import { motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { type Box, type Doc, type PageRef, imageUrl } from "./api";

type Props = { page: PageRef & { boxes?: Box[] }; doc: Doc; onOpen: (page: PageRef) => void; onClose: () => void };

const control =
  "min-h-10 rounded-md border border-line bg-white px-3 text-sm font-semibold hover:border-ledger disabled:opacity-40 disabled:hover:border-line";

export default function Viewer({ page, doc, onOpen, onClose }: Props) {
  const [zoomed, setZoomed] = useState(false);
  const [state, setState] = useState<"loading" | "ready" | "failed">("loading");
  const frame = useRef<HTMLDivElement>(null);
  const image = useRef<HTMLImageElement>(null);
  const place = doc.pages.indexOf(page.page_num);
  const boxes = page.boxes ?? [];

  // An image from the cache can finish before React listens for its load event.
  useEffect(() => {
    if (image.current?.complete && image.current.naturalWidth) setState("ready");
  }, []);

  useEffect(() => {
    const box = boxes[0];
    if (state !== "ready" || !box || !frame.current || !image.current) return;
    frame.current.scrollTo({
      top: box.y * image.current.clientHeight - frame.current.clientHeight / 3,
      left: box.x * image.current.clientWidth - 24,
    });
  }, [state, zoomed]); // eslint-disable-line react-hooks/exhaustive-deps

  const step = (by: number) => onOpen({ ...page, page_num: doc.pages[place + by] });

  return (
    <section aria-label="Source page" className="flex h-full flex-col">
      <header className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 border-b border-line bg-white px-4 py-3">
        <div className="min-w-0 flex-1 basis-56">
          <h2 className="font-semibold leading-snug">{doc.title}</h2>
          <p className="text-sm text-muted">
            Page {page.page_num} of the PDF.{" "}
            <a
              className="text-ledger underline underline-offset-2"
              href={`${doc.source_url}#page=${page.page_num}`}
              target="_blank"
              rel="noreferrer"
            >
              Open the original
            </a>
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button className={control} disabled={place <= 0} onClick={() => step(-1)} aria-label="Previous page">←</button>
          <button className={control} disabled={place >= doc.pages.length - 1} onClick={() => step(1)} aria-label="Next page">→</button>
          <button className={control} onClick={() => setZoomed(!zoomed)}>{zoomed ? "Fit width" : "Zoom in"}</button>
          <button className={control} onClick={onClose}>Close</button>
        </div>
      </header>
      {page.boxes?.length === 0 && (
        <p className="border-b border-line bg-white px-4 py-2 text-sm text-muted">
          The quote could not be marked on this page. Please look for it yourself.
        </p>
      )}
      <div ref={frame} tabIndex={0} role="region" aria-label="Page image" className="relative min-h-0 flex-1 overflow-auto bg-line/60 p-3 md:p-4">
        {state === "failed" ? (
          <p className="p-6 text-center">This page image could not be loaded. Check that the API is running.</p>
        ) : (
          <motion.div
            className={`relative mx-auto bg-white shadow-sm ${zoomed ? "w-[200%]" : "w-full max-w-4xl"}`}
            animate={{ opacity: state === "ready" ? 1 : 0 }}
            initial={{ opacity: 0 }}
            transition={{ duration: 0.2, ease: "easeOut" }}
          >
            <img
              ref={image}
              src={imageUrl(page)}
              alt={`${doc.title}, page ${page.page_num}`}
              className="block w-full"
              onLoad={() => setState("ready")}
              onError={() => setState("failed")}
            />
            {state === "ready" && boxes.map((box, number) => (
              <motion.span
                key={number}
                aria-hidden
                className="absolute origin-left rounded-xs bg-marker mix-blend-multiply"
                style={{
                  left: `${box.x * 100 - 0.6}%`,
                  top: `${box.y * 100 - 0.2}%`,
                  width: `${box.w * 100 + 1.2}%`,
                  height: `${box.h * 100 + 0.4}%`,
                }}
                initial={{ scaleX: 0 }}
                animate={{ scaleX: 1 }}
                transition={{ duration: 0.4, ease: "easeOut", delay: 0.15 }}
              />
            ))}
          </motion.div>
        )}
      </div>
    </section>
  );
}
