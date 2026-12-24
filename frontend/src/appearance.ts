import type { Appearance } from "./api/client";

export const DEFAULT_APPEARANCE: Appearance = {
  app_name: "Blink-1082",
  theme: "dark",
  accent_color: "#ef4444",
  background_color: "#111827",
  log_retention_days: 90,
};

/** Black or white, whichever is easier to read on the given color. */
function readableOn(hex: string): string {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const value = parseInt(hex.slice(i, i + 2), 16) / 255;
    return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  });
  const light = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  return (light + 0.05) / 0.05 > 1.05 / (light + 0.05) ? "#000000" : "#ffffff";
}

export function applyAppearance(look: Appearance): void {
  const root = document.documentElement;
  root.dataset.theme = look.theme;
  root.style.colorScheme = look.theme;
  root.style.setProperty("--accent", look.accent_color);
  root.style.setProperty("--on-accent", readableOn(look.accent_color));
  root.style.setProperty("--page", look.background_color);
  document.title = look.app_name;
}
