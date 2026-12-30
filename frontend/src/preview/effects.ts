import { type Column, HEIGHT, WIDTH } from "./compose";

export const EFFECTS: Record<string, [string, string][]> = {
  Basic: [
    ["rotate", "Scroll"],
    ["compressed", "Scroll, narrow letters"],
    ["hold", "Hold still"],
    ["flash", "Flash"],
    ["auto", "Automatic mix"],
    ["cycle", "Changing colors"],
    ["twinkle", "Twinkle"],
  ],
  "Roll and wipe": [
    ["scroll", "Push up"],
    ["roll_up", "Roll up"],
    ["roll_down", "Roll down"],
    ["roll_left", "Roll left"],
    ["roll_right", "Roll right"],
    ["roll_in", "Roll in"],
    ["roll_out", "Roll out"],
    ["wipe_up", "Wipe up"],
    ["wipe_down", "Wipe down"],
    ["wipe_left", "Wipe left"],
    ["wipe_right", "Wipe right"],
    ["wipe_in", "Wipe in"],
    ["wipe_out", "Wipe out"],
  ],
  Special: [
    ["sparkle", "Sparkle"],
    ["snow", "Snow"],
    ["interlock", "Interlock"],
    ["switch", "Switch"],
    ["spray", "Spray"],
    ["starburst", "Starburst"],
  ],
  "Built-in animations": [
    ["welcome", "Welcome"],
    ["thank_you", "Thank you"],
    ["slot_machine", "Slot machine"],
    ["fireworks", "Fireworks"],
    ["cherry_bomb", "Cherry bomb"],
    ["no_smoking", "No smoking"],
    ["dont_drink_drive", "Don't drink and drive"],
    ["animal", "Running animal or fish"],
    ["car", "Turbo car or balloon"],
    ["newsflash", "Newsflash (newer signs)"],
    ["trumpet", "Trumpet (newer signs)"],
  ],
};
export const SPEEDS = ["", "1, slowest", "2", "3", "4, normal", "5, fastest"];
export const ANIMATIONS = new Set(EFFECTS["Built-in animations"].map(([key]) => key));

const AUTOMATIC = ["roll_left", "wipe_in", "snow", "roll_up", "interlock", "wipe_right", "starburst"];

/** A number from 0 to 1 that looks random but is always the same for the same dot. */
export function noise(x: number, y: number, seed = 0): number {
  const value = Math.sin(x * 12.9898 + y * 78.233 + seed * 37.719) * 43758.5453;
  return value - Math.floor(value);
}

type Screen = (x: number, y: number) => number;
const screen =
  (page: Column[]): Screen =>
  (x, y) =>
    page[x]?.dots[y] ?? 0;

/** Moves `to` in behind `from` by `step` rows, within rows `top` to `top + size - 1`. */
function rollRows(from: Screen, to: Screen, x: number, y: number, step: number, top: number, size: number, up: boolean) {
  const row = y - top;
  const source = up ? row + step : row - step;
  if (source >= 0 && source < size) return from(x, top + source);
  return to(x, top + source + (up ? -size : size));
}

/** The dot at x, y when the change from one page to the next is `p` complete, from 0 to 1. */
export function transition(mode: string, before: Column[], after: Column[], p: number, page: number) {
  const from = screen(before);
  const to = screen(after);
  const name = mode === "auto" ? AUTOMATIC[page % AUTOMATIC.length] : mode;
  const rows = Math.round(p * HEIGHT);
  const columns = Math.round(p * WIDTH);
  // The upper half has one row more than the lower half.
  const half = Math.ceil(HEIGHT / 2);
  const roll = (x: number, y: number, inward: boolean) =>
    y < half
      ? rollRows(from, to, x, y, Math.round(p * half), 0, half, !inward)
      : rollRows(from, to, x, y, Math.round(p * (HEIGHT - half)), half, HEIGHT - half, inward);
  const slide = (x: number, y: number, step: number) => {
    if (x + step < 0) return to(x + step + WIDTH, y);
    return x + step < WIDTH ? from(x + step, y) : to(x + step - WIDTH, y);
  };

  const shapes: Record<string, Screen> = {
    scroll: (x, y) => rollRows(from, to, x, y, rows, 0, HEIGHT, true),
    roll_up: (x, y) => rollRows(from, to, x, y, rows, 0, HEIGHT, true),
    roll_down: (x, y) => rollRows(from, to, x, y, rows, 0, HEIGHT, false),
    roll_left: (x, y) => slide(x, y, columns),
    roll_right: (x, y) => slide(x, y, -columns),
    roll_in: (x, y) => roll(x, y, true),
    roll_out: (x, y) => roll(x, y, false),
    wipe_up: (x, y) => (y >= HEIGHT - rows ? to(x, y) : from(x, y)),
    wipe_down: (x, y) => (y < rows ? to(x, y) : from(x, y)),
    wipe_left: (x, y) => (x >= WIDTH - columns ? to(x, y) : from(x, y)),
    wipe_right: (x, y) => (x < columns ? to(x, y) : from(x, y)),
    wipe_in: (x, y) => (Math.min(y, HEIGHT - 1 - y) < p * half ? to(x, y) : from(x, y)),
    wipe_out: (x, y) => (Math.abs(y - half + 1) < p * half ? to(x, y) : from(x, y)),
    sparkle: (x, y) => (noise(x, y) < p ? to(x, y) : from(x, y)),
    snow: (x, y) => {
      if (p >= 1) return to(x, y);
      // Each lit dot starts to fall at its own time and takes a third of the change to land.
      for (let landing = y; landing < HEIGHT; landing++) {
        const fallen = Math.min(1, (p - noise(x, landing) * 0.67) / 0.33);
        if (fallen > 0 && to(x, landing) && Math.floor(landing * fallen) === y) return to(x, landing);
      }
      return noise(x, y, 1) > p ? from(x, y) : 0;
    },
    interlock: (x, y) => slide(x, y, y % 2 ? columns : -columns),
    switch: (x, y) => {
      const up = Math.floor(x / 6) % 2 === 0;
      const step = Math.round((p < 0.5 ? p : 1 - p) * 2 * HEIGHT);
      const source = up ? y + step : y - step;
      if (source < 0 || source >= HEIGHT) return 0;
      return p < 0.5 ? from(x, source) : to(x, source);
    },
    spray: (x, y) => (WIDTH - x + noise(x, y) * 25 < p * (WIDTH + 26) ? to(x, y) : from(x, y)),
    starburst: (x, y) => {
      const distance = Math.min(...[14, 40, 66].map((center) => Math.hypot(x - center, (y - 3) * 2)));
      return distance + noise(x, y) * 5 < p * 21 ? to(x, y) : from(x, y);
    },
  };
  return shapes[name] ?? to;
}
