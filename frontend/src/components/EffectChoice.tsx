import { EFFECTS, SPEEDS } from "../preview/effects";
import { Field, fieldStyle } from "./ui";

export function EffectChoice({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  return (
    <Field label="Effect">
      {(id) => (
        <select id={id} className={fieldStyle} value={value} onChange={(e) => onChange(e.target.value)}>
          {Object.entries(EFFECTS).map(([group, effects]) => (
            <optgroup key={group} label={group}>
              {effects.map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </optgroup>
          ))}
        </select>
      )}
    </Field>
  );
}

export function SpeedChoice({ value, onChange }: { value: number; onChange: (value: number) => void }) {
  return (
    <Field label="Speed">
      {(id) => (
        <select id={id} className={fieldStyle} value={value} onChange={(e) => onChange(Number(e.target.value))}>
          {[1, 2, 3, 4, 5].map((speed) => (
            <option key={speed} value={speed}>
              {SPEEDS[speed]}
            </option>
          ))}
        </select>
      )}
    </Field>
  );
}
