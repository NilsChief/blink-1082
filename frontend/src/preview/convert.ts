import { DOT_COLORS } from "./LedPreview";

const HEIGHT = 7;
const COLORS = DOT_COLORS.slice(1).map((hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)));

/** Shrinks an image file to 7 dots high. `brightness` from 0 to 255 is the darkest dot to light. */
export async function convertImage(file: File, brightness: number, color: number | null) {
  const bitmap = await createImageBitmap(file);
  const width = Math.min(255, Math.max(1, Math.round((bitmap.width * HEIGHT) / bitmap.height)));
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = HEIGHT;
  const context = canvas.getContext("2d")!;
  context.imageSmoothingQuality = "high";
  context.drawImage(bitmap, 0, 0, width, HEIGHT);
  bitmap.close();
  const { data } = context.getImageData(0, 0, width, HEIGHT);
  let pixels = "";
  for (let i = 0; i < data.length; i += 4) {
    // Transparent areas count as black.
    const rgb = [data[i], data[i + 1], data[i + 2]].map((value) => (value * data[i + 3]) / 255);
    pixels += Math.max(...rgb) < brightness ? 0 : (color ?? nearest(rgb));
  }
  return { width, height: HEIGHT, pixels };
}

function nearest(rgb: number[]): number {
  const distances = COLORS.map((color) => color.reduce((sum, value, i) => sum + (value - rgb[i]) ** 2, 0));
  return distances.indexOf(Math.min(...distances)) + 1;
}
