import type { Part, Picture, TextPart } from "../api/client";
import { Button, Field, fieldStyle } from "./ui";

const COLORS = {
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
const FONTS = { seven: "Normal", fancy: "Fancy", five: "Small capitals" };
const WIDTHS = { normal: "Normal", wide: "Wide", double: "Double wide" };

function Choice({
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
                id={id}
                rows={2}
                maxLength={500}
                className={fieldStyle}
                value={part.text}
                onChange={(e) => change({ text: e.target.value })}
              />
            )}
          </Field>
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
