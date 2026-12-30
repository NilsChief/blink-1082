import { useEffect, useRef } from "react";
import type { Part, Picture } from "../api/client";
import { AUTO, BLANK, type Column, compose, HEIGHT, pages, WIDTH } from "./compose";
import { ANIMATIONS, noise, transition } from "./effects";

/** Dot colors 0 (off) to 8, in the order of the sign's own codes. */
export const DOT_COLORS = [
  "#1f1f22",
  "#ff2a1a",
  "#2bff3a",
  "#ffb000",
  "#a31a10",
  "#1a8f24",
  "#a0651a",
  "#ff7a00",
  "#f2ff1a",
];
const DOT = 10;

// Estimates, by speed 1 to 5. To be adjusted once timed against the real sign.
const COLUMNS_PER_SECOND = [0, 20, 28, 38, 52, 75];
const HOLD_SECONDS = [0, 5, 4, 3, 2, 1.2];
const CHANGE_SECONDS = 0.9;
const FLASHES_PER_SECOND = 2;

export function drawDots(context: CanvasRenderingContext2D, width: number, height: number, dot: (x: number, y: number) => number) {
  context.fillStyle = "#0b0b0c";
  context.fillRect(0, 0, width * DOT, height * DOT);
  const paths = DOT_COLORS.map(() => new Path2D());
  for (let x = 0; x < width; x++) {
    for (let y = 0; y < height; y++) {
      const path = paths[dot(x, y)];
      path.moveTo(x * DOT + 9, y * DOT + 5);
      path.arc(x * DOT + 5, y * DOT + 5, 4, 0, Math.PI * 2);
    }
  }
  paths.forEach((path, color) => {
    context.fillStyle = DOT_COLORS[color];
    context.fill(path);
  });
}

interface Props {
  parts: Part[];
  /** The sign's characters for each part, from the server. */
  codes: number[][];
  pictures: Picture[];
  mode: string;
  speed: number;
}

export function LedPreview({ parts, codes, pictures, mode, speed }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const context = canvas.current?.getContext("2d");
    if (!context) return;
    const items = compose(parts, codes, pictures);
    const all = items.flatMap((item) => item.columns);
    // Narrow letters are about half as wide, so each pair of columns becomes one.
    const strip =
      mode === "compressed"
        ? all.filter((_, i) => i % 2 === 0).map((column, i) => ({
            ...column,
            dots: column.dots.map((dot, y) => dot || (all[i * 2 + 1]?.dots[y] ?? 0)),
          }))
        : all;
    const still = pages(items);
    const empty: Column[] = Array<Column>(WIDTH).fill(BLANK);
    const moving = mode === "rotate" || mode === "compressed";
    const started = performance.now();
    let frame = 0;
    let last = -1;

    const tick = (now: number) => {
      frame = requestAnimationFrame(tick);
      const seconds = Math.max(0, now - started) / 1000;
      // 30 pictures a second is plenty for a sign.
      const count = Math.floor(seconds * 30);
      if (count === last) return;
      last = count;
      const dark = Math.floor(seconds * FLASHES_PER_SECOND * 2) % 2 === 1;

      let dot: (x: number, y: number) => number;
      let flashes: (x: number) => boolean;
      let round: number;
      if (moving) {
        const length = strip.length + WIDTH;
        const step = Math.floor(seconds * COLUMNS_PER_SECOND[speed]);
        round = Math.floor(step / length);
        const offset = (step % length) - WIDTH;
        dot = (x, y) => strip[x + offset]?.dots[y] ?? 0;
        flashes = (x) => strip[x + offset]?.flash ?? false;
      } else {
        const each = HOLD_SECONDS[speed] + CHANGE_SECONDS;
        round = Math.floor(seconds / each);
        const page = still.length ? still[round % still.length] : empty;
        const before = round && still.length ? still[(round - 1) % still.length] : empty;
        const done = Math.min(1, (seconds - round * each) / CHANGE_SECONDS);
        dot = transition(mode, before, page, done, round);
        flashes = (x) => page[x]?.flash ?? false;
      }

      drawDots(context, WIDTH, HEIGHT, (x, y) => {
        const color = dot(x, y);
        if (!color || (dark && (mode === "flash" || flashes(x)))) return 0;
        if (mode === "twinkle" && noise(x, y, Math.floor(seconds * 6)) > 0.8) return 0;
        if (mode === "cycle") return [1, 3, 2][Math.floor(seconds * 2) % 3];
        return color === AUTO ? [1, 2, 3][round % 3] : color;
      });
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [parts, codes, pictures, mode, speed]);

  const text = codes.map((part) => String.fromCharCode(...part)).join("");
  return (
    <div>
      <div className="rounded-lg border-4 border-neutral-800 bg-[#0b0b0c] p-2">
        <canvas
          ref={canvas}
          width={WIDTH * DOT}
          height={HEIGHT * DOT}
          className="block w-full"
          role="img"
          aria-label={`Sign preview: ${text || "no text"}`}
        />
      </div>
      <p className="mt-2 text-sm text-quiet">
        {ANIMATIONS.has(mode)
          ? "The sign plays its own animation with this effect. The preview shows only your message."
          : "Letters match the sign's manual. Speeds, effects and color mixes are close, not exact."}
      </p>
    </div>
  );
}
