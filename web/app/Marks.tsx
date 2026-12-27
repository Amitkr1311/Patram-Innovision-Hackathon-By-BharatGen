import { motion } from "motion/react";
import type { Box } from "./api";

type Props = { boxes: Box[]; figures: Box[]; ratio: number; delay?: number; circleDelay?: number };

/** The auditor's marks on a page image: a highlighter over the quoted rows, a red pencil round the figure. */
export default function Marks({ boxes, figures, ratio, delay = 0.2, circleDelay = 0.8 }: Props) {
  return (
    <>
      {boxes.map((box, number) => (
        <motion.span
          key={`row${number}`}
          aria-hidden
          className="absolute origin-left rounded-xs bg-thread mix-blend-multiply"
          style={{
            left: `${box.x * 100 - 0.6}%`,
            top: `${box.y * 100 - 0.25}%`,
            width: `${box.w * 100 + 1.2}%`,
            height: `${box.h * 100 + 0.5}%`,
          }}
          initial={{ scaleX: 0 }}
          animate={{ scaleX: 1 }}
          transition={{ duration: 0.5, ease: "easeOut", delay }}
        />
      ))}
      {figures.map((box, number) => {
        const [padX, padY] = [box.h * ratio * 0.9, box.h * 0.32];
        const [width, height] = [box.w + 2 * padX, box.h + 2 * padY];
        const w = (40 * width) / (height * ratio);
        return (
          <svg
            key={`figure${number}`}
            aria-hidden
            viewBox={`0 0 ${w} 40`}
            className="absolute overflow-visible fill-none stroke-pencil"
            style={{
              left: `${(box.x - padX) * 100}%`,
              top: `${(box.y - padY) * 100}%`,
              width: `${width * 100}%`,
              height: `${height * 100}%`,
            }}
          >
            <motion.path
              d={`M${w * 0.64} 3C${w * 0.2} -1 1 7 1.5 21C2 36 ${w * 0.3} 39 ${w * 0.55} 38C${w * 0.85} 37 ${w - 1} 32 ${w - 1.5} 20C${w - 2} 8 ${w * 0.75} 1 ${w * 0.44} 6`}
              strokeWidth={3.5}
              strokeLinecap="round"
              initial={{ pathLength: 0, opacity: 0 }}
              animate={{ pathLength: 1, opacity: 1 }}
              transition={{ pathLength: { duration: 0.6, ease: "easeInOut", delay: circleDelay }, opacity: { duration: 0.01, delay: circleDelay } }}
            />
          </svg>
        );
      })}
    </>
  );
}
