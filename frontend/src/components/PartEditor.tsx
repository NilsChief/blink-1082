import { useRef } from "react";
import type { Part, Picture, TextPart } from "../api/client";
import { Button, Field, fieldStyle } from "./ui";

export const COLORS = {
  red: "Red",
  green: "Green",
  amber: "Amber",
  orange: "Orange",
  yellow: "Yellow",
  dim_red: "Dim red",
  dim_green: "Dim green",
  brown: "Brown",
  rainbow1: "Rainbow 1",
  rainbow2: "Rainbow 2",
  mix: "Color mix",
  auto: "Automatic",
};
export const FONTS = { seven: "Normal", fancy: "Fancy", five: "Small capitals" };
const WIDTHS = { normal: "Normal", wide: "Wide", double: "Double wide" };

const SYMBOLS = {
  "♥": "Heart",
  "↑": "Up arrow",
  "↓": "Down arrow",
  "←": "Left arrow",
  "→": "Right arrow",
  "♪": "Musical note",
  "☎": "Telephone",
  "☕": "Mug",
  "🚗": "Car",
  "⛵": "Sail boat",
  "⚽": "Ball",
  "🟡": "Pac-Man",
  "🦏": "Rhino",
  "🍾": "Bottle",
  "♿": "Wheelchair",
  "📡": "Satellite dish",
  "💾": "Diskette",
  "🖨": "Printer",
  "♂": "Male",
  "♀": "Female",
  "∞": "Infinity",
  "©": "Copyright",
};

export function Choice({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: Record<string, string>;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <Field label={label}>
      {(id) => (
        <select id={id} className={fieldStyle} value={value} onChange={(e) => onChange(e.target.value)}>
          {Object.entries(options).map(([key, text]) => (
            <option key={key} value={key}>
              {text}
            </option>
          ))}
        </select>
      )}
    </Field>
  );
}

interface Props {
  part: Part;
  number: number;
  count: number;
  pictures: Picture[];
  onChange: (part: Part) => void;
  onRemove: () => void;
  onMove: (step: 1 | -1) => void;
}

export function PartEditor({ part, number, count, pictures, onChange, onRemove, onMove }: Props) {
  const change = (next: Partial<TextPart>) => onChange({ ...(part as TextPart), ...next });
  const box = useRef<HTMLTextAreaElement>(null);

  /** Puts a symbol where the cursor is. */
  function insert(symbol: string) {
    if (part.type !== "text" || part.text.length + symbol.length > 500) return;
    const start = box.current?.selectionStart ?? part.text.length;
    const end = box.current?.selectionEnd ?? start;
    change({ text: part.text.slice(0, start) + symbol + part.text.slice(end) });
    // Wait until the new text is in the box before moving the cursor behind the symbol.
    requestAnimationFrame(() => box.current?.setSelectionRange(start + symbol.length, start + symbol.length));
  }
  return (
    <fieldset className="space-y-3 rounded-lg border border-line p-4">
      {count > 1 && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="mr-auto text-sm font-medium">Part {number}</span>
          <Button disabled={number === 1} aria-label={`Move part ${number} earlier`} onClick={() => onMove(-1)}>
            Up
          </Button>
          <Button disabled={number === count} aria-label={`Move part ${number} later`} onClick={() => onMove(1)}>
            Down
          </Button>
          <Button aria-label={`Remove part ${number}`} onClick={onRemove}>
            Remove
          </Button>
        </div>
      )}
      {part.type === "picture" ? (
        <Choice
          label="Picture"
          options={Object.fromEntries(pictures.map((picture) => [picture.id, picture.name]))}
          value={String(part.image_id)}
          onChange={(id) => onChange({ type: "picture", image_id: Number(id) })}
        />
      ) : (
        <>
          <Field label="Text">
            {(id) => (
              <textarea
                ref={box}
                id={id}
                rows={2}
                maxLength={500}
                className={fieldStyle}
                value={part.text}
                onChange={(e) => change({ text: e.target.value })}
              />
            )}
          </Field>
          <details>
            <summary className="cursor-pointer text-sm text-quiet">Add a symbol</summary>
            {part.font === "five" ? (
              <p className="mt-2 text-sm">The small capitals font has no symbols. Choose another font first.</p>
            ) : (
              <div className="mt-2 flex flex-wrap gap-1">
                {Object.entries(SYMBOLS).map(([symbol, name]) => (
                  <button
                    key={symbol}
                    type="button"
                    title={name}
                    aria-label={name}
                    className="size-9 rounded-lg border border-line bg-field text-lg hover:brightness-110"
                    onClick={() => insert(symbol)}
                  >
                    {symbol}
                  </button>
                ))}
              </div>
            )}
          </details>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Choice label="Color" options={COLORS} value={part.color} onChange={(color) => change({ color })} />
            <Choice label="Font" options={FONTS} value={part.font} onChange={(font) => change({ font })} />
            <Choice label="Width" options={WIDTHS} value={part.width} onChange={(width) => change({ width })} />
            <label className="flex items-center gap-2 text-sm lg:self-end lg:pb-2.5">
              <input type="checkbox" checked={part.flash} onChange={(e) => change({ flash: e.target.checked })} />
              Flash this text
            </label>
          </div>
        </>
      )}
    </fieldset>
  );
}
