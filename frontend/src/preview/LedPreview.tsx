import { useEffect, useRef } from "react";
import { textColumns } from "./font";

export const LED_COLORS: Record<string, { label: string; rgb: string }> = {
  red: { label: "Red", rgb: "#ff2a1a" },
  green: { label: "Green", rgb: "#2bff3a" },
  amber: { label: "Amber", rgb: "#ffb000" },
  orange: { label: "Orange", rgb: "#ff7a00" },
  yellow: { label: "Yellow", rgb: "#f2ff1a" },
  dim_red: { label: "Dim red", rgb: "#a31a10" },
  dim_green: { label: "Dim green", rgb: "#1a8f24" },
  brown: { label: "Brown", rgb: "#a0651a" },
};

const WIDTH = 80;
const HEIGHT = 7;
const DOT = 10;

// Estimates. To be adjusted once timed against the real sign.
const COLUMNS_PER_SECOND = [0, 20, 28, 38, 52, 75];
const HOLD_SECONDS = [0, 5, 4, 3, 2, 1.2];
const FLASHES_PER_SECOND = 2;

/** Splits text that is too wide for the sign into pages, between words where possible. */
export function pages(text: string): string[] {
  const result: string[] = [];
  let page = "";
  for (let word of text.split(" ")) {
    if (textColumns(page ? `${page} ${word}` : word).length <= WIDTH) {
      page = page ? `${page} ${word}` : word;
      continue;
    }
    if (page) result.push(page);
    while (textColumns(word).length > WIDTH) {
      let fit = word.length - 1;
      while (textColumns(word.slice(0, fit)).length > WIDTH) fit--;
      result.push(word.slice(0, fit));
      word = word.slice(fit);
    }
    page = word;
  }
  if (page) result.push(page);
  return result;
}

interface Props {
  /** Text already converted to the sign's characters. */
  text: string;
  color: string;
  mode: string;
  speed: number;
}

export function LedPreview({ text, color, mode, speed }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const context = canvas.current?.getContext("2d");
    if (!context) return;
    const lit = LED_COLORS[color]?.rgb ?? "#ffffff";
    const all = textColumns(text);
    const still = pages(text).map(textColumns);
    const started = performance.now();
    let frame = 0;
    let shown = "";

    const draw = (columnAt: (x: number) => number, key: string) => {
      if (key === shown) return;
      shown = key;
      context.fillStyle = "#0b0b0c";
      context.fillRect(0, 0, WIDTH * DOT, HEIGHT * DOT);
      for (const on of [false, true]) {
        context.fillStyle = on ? lit : "#1f1f22";
        context.beginPath();
        for (let x = 0; x < WIDTH; x++) {
          for (let y = 0; y < HEIGHT; y++) {
            if (Boolean((columnAt(x) >> y) & 1) !== on) continue;
            const cx = x * DOT + DOT / 2;
            const cy = y * DOT + DOT / 2;
            context.moveTo(cx + 4, cy);
            context.arc(cx, cy, 4, 0, Math.PI * 2);
          }
        }
        context.fill();
      }
    };

    const tick = (now: number) => {
      const seconds = Math.max(0, now - started) / 1000;
      if (mode === "rotate") {
        const step = Math.floor(seconds * COLUMNS_PER_SECOND[speed]) % (all.length + WIDTH);
        draw((x) => all[x + step - WIDTH] ?? 0, `r${step}`);
      } else {
        const index = still.length ? Math.floor(seconds / HOLD_SECONDS[speed]) % still.length : 0;
        const page = still[index] ?? [];
        const dark = mode === "flash" && Math.floor(seconds * FLASHES_PER_SECOND * 2) % 2 === 1;
        const left = Math.floor((WIDTH - page.length) / 2);
        draw((x) => (dark ? 0 : (page[x - left] ?? 0)), `p${index}${dark}`);
      }
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [text, color, mode, speed]);

  return (
    <div className="rounded-lg border-4 border-neutral-800 bg-[#0b0b0c] p-2">
      <canvas
        ref={canvas}
        width={WIDTH * DOT}
        height={HEIGHT * DOT}
        className="block w-full"
        role="img"
        aria-label={`Sign preview: ${text || "empty"}`}
      />
    </div>
  );
}
