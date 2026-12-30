import type { Part, Picture } from "../api/client";
import { FANCY, FIVE, FONT_START, SEVEN, SYMBOL_START, SYMBOLS } from "./fonts";

export const HEIGHT = 7;
export const WIDTH = 80;

/** Dot colors 1 to 8 are the sign's own. AUTO is replaced while the preview runs. */
export const AUTO = 9;
export interface Column {
  dots: number[];
  flash: boolean;
}
export const BLANK: Column = { dots: Array<number>(HEIGHT).fill(0), flash: false };

/** A letter, space or picture. */
interface Item {
  columns: Column[];
  space: boolean;
}

const SOLID = ["red", "green", "amber", "dim_red", "dim_green", "brown", "orange", "yellow"];
const FONTS: Record<string, string[]> = { seven: SEVEN, fancy: FANCY, five: FIVE };
const RAINBOW = [1, 7, 3, 8, 2];

// Not in the manual, so these are estimates.
const SPACE_WIDTH = 3;
const FIVE_HIGH_TOP = 2;

/** The dot color for a letter. How the sign lays out its color mixes is an estimate. */
function dotColor(color: string, x: number, y: number, letter: number): number {
  if (color === "rainbow1") return RAINBOW[Math.min(4, Math.floor((y * 5) / HEIGHT))];
  if (color === "rainbow2") return RAINBOW[Math.floor((x + y) / 3) % 5];
  if (color === "mix") return [1, 2, 3][letter % 3];
  if (color === "auto") return AUTO;
  return SOLID.indexOf(color) + 1;
}

function glyph(code: number, font: string): number[] {
  if (code === 32) return Array<number>(SPACE_WIDTH).fill(0);
  if (code === 126) return [0];
  const hex = SYMBOLS[code - SYMBOL_START] ?? FONTS[font][code - FONT_START] ?? "";
  const shift = font === "five" ? FIVE_HIGH_TOP : 0;
  return (hex.match(/../g) ?? []).map((column) => parseInt(column, 16) << shift);
}

function widen(columns: number[], width: string): number[] {
  // Wide thickens each stroke by a dot, like the manual's "fat" letters. Double repeats columns.
  if (width === "wide") return [...columns, 0].map((column, i) => column | (columns[i - 1] ?? 0));
  if (width === "double") return columns.flatMap((column) => [column, column]);
  return columns;
}

/** Turns a message into letters and pictures. `codes` holds the sign's characters for each part. */
export function compose(parts: Part[], codes: number[][], pictures: Picture[]): Item[] {
  let x = 0;
  let letter = 0;
  return parts.flatMap((part, index): Item[] => {
    if (part.type === "picture") {
      const picture = pictures.find((item) => item.id === part.image_id);
      if (!picture) return [];
      return [{ columns: pictureColumns(picture), space: false }];
    }
    return (codes[index] ?? []).map((code) => {
      const gap = part.width === "double" ? [0, 0] : [0];
      const bits = [...widen(glyph(code, part.font), part.width), ...gap];
      const columns = bits.map((column) => {
        const dots = BLANK.dots.map((_, y) => ((column >> y) & 1 ? dotColor(part.color, x, y, letter) : 0));
        x++;
        return { dots, flash: part.flash };
      });
      if (code !== 32) letter++;
      return { columns, space: code === 32 };
    });
  });
}

export function pictureColumns(picture: Pick<Picture, "width" | "height" | "pixels">): Column[] {
  return Array.from({ length: picture.width }, (_, x) => ({
    dots: BLANK.dots.map((_, y) => Number(picture.pixels[y * picture.width + x] ?? 0)),
    flash: false,
  }));
}

/** Splits a message that is too wide for the sign into pages, between words where possible. */
export function pages(items: Item[]): Column[][] {
  const words: { columns: Column[]; space: boolean }[] = [];
  for (const { columns, space } of items) {
    const last = words.at(-1);
    if (last && last.space === space) last.columns.push(...columns);
    else words.push({ columns: [...columns], space });
  }
  const result: Column[][] = [];
  let page: Column[] = [];
  for (const { columns, space } of words) {
    // The empty column after the last letter may hang over the edge.
    if (page.length + columns.length > WIDTH + 1) {
      if (page.length) result.push(page);
      page = [];
      if (space) continue;
    }
    page.push(...columns);
    while (page.length > WIDTH + 1) result.push(page.splice(0, WIDTH));
  }
  if (page.length) result.push(page);
  return result.map((columns) => {
    const left = Math.max(0, Math.floor((WIDTH + 1 - columns.length) / 2));
    return Array.from({ length: WIDTH }, (_, x) => columns[x - left] ?? BLANK);
  });
}
