import { type FormEvent, type PointerEvent, useEffect, useRef, useState } from "react";
import { type Picture, post, put, remove } from "../api/client";
import type { NoticeText } from "../api/results";
import { useLoad } from "../api/useLoad";
import { Button, Field, fieldStyle, Notice, PageTitle, Panel } from "../components/ui";
import { convertImage } from "../preview/convert";
import { DOT_COLORS, drawDots } from "../preview/LedPreview";

type Drawing = Pick<Picture, "width" | "height" | "pixels">;
const COLOR_NAMES = ["Off", "Red", "Green", "Amber", "Dim red", "Dim green", "Brown", "Orange", "Yellow"];
const blank = (width: number, height = 7): Drawing => ({ width, height, pixels: "0".repeat(width * height) });

/** Changes the size and keeps the dots at the top left. */
function resize({ width, height, pixels }: Drawing, newWidth: number): Drawing {
  const rows = Array.from({ length: height }, (_, y) =>
    pixels
      .slice(y * width, (y + 1) * width)
      .slice(0, newWidth)
      .padEnd(newWidth, "0"),
  );
  return { width: newWidth, height, pixels: rows.join("") };
}

function Dots({ drawing, label }: { drawing: Drawing; label: string }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const { width, height, pixels } = drawing;
  useEffect(() => {
    const context = canvas.current?.getContext("2d");
    if (context) drawDots(context, width, height, (x, y) => Number(pixels[y * width + x]));
  }, [width, height, pixels]);
  return (
    <canvas ref={canvas} width={width * 10} height={height * 10} role="img" aria-label={label} className="block w-full" />
  );
}

export function Pictures() {
  const { data, error, reload } = useLoad<Picture[]>("/images");
  const [editing, setEditing] = useState<number | null>(null);
  const [name, setName] = useState("");
  const [drawing, setDrawing] = useState(blank(16));
  const [history, setHistory] = useState<Drawing[]>([]);
  const [color, setColor] = useState(1);
  const [file, setFile] = useState<File | null>(null);
  const [brightness, setBrightness] = useState(100);
  const [oneColor, setOneColor] = useState(false);
  const [asking, setAsking] = useState<number | null>(null);
  const [notice, setNotice] = useState<NoticeText | null>(null);

  const fail = (problem: unknown) => setNotice({ tone: "bad", text: (problem as Error).message });
  const change = (next: Drawing) => {
    setHistory([...history.slice(-49), drawing]);
    setDrawing(next);
  };

  function open(picture: Picture | null) {
    setEditing(picture?.id ?? null);
    setName(picture?.name ?? "");
    setDrawing(picture ?? blank(16));
    setHistory([]);
    setFile(null);
    setNotice(null);
  }

  // Converts again whenever the file or its settings change.
  useEffect(() => {
    if (!file) return;
    let current = true;
    convertImage(file, brightness, oneColor ? color || 1 : null)
      .then((next) => current && setDrawing(next))
      .catch(() => {
        if (current) setNotice({ tone: "bad", text: "That file isn't a picture this browser can open." });
      });
    return () => {
      current = false;
    };
  }, [file, brightness, oneColor, color]);

  function paint(event: PointerEvent<HTMLDivElement>, start: boolean) {
    if (!start && event.buttons !== 1) return;
    const box = event.currentTarget.getBoundingClientRect();
    const x = Math.floor(((event.clientX - box.left) / box.width) * drawing.width);
    const y = Math.floor(((event.clientY - box.top) / box.height) * drawing.height);
    if (x < 0 || y < 0 || x >= drawing.width || y >= drawing.height) return;
    // Drawing by hand ends the conversion, so that it can't overwrite the dots.
    setFile(null);
    const at = y * drawing.width + x;
    if (start) setHistory([...history.slice(-49), drawing]);
    setDrawing((now) => ({ ...now, pixels: now.pixels.slice(0, at) + color + now.pixels.slice(at + 1) }));
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    try {
      const body = { name, width: drawing.width, height: drawing.height, pixels: drawing.pixels };
      const saved = await (editing ? put<Picture>(`/images/${editing}`, body) : post<Picture>("/images", body));
      setEditing(saved.id);
      setFile(null);
      setNotice({ tone: "good", text: "Saved. You can now add it to a message." });
      await reload();
    } catch (problem) {
      fail(problem);
    }
  }

  return (
    <div className="space-y-6">
      <PageTitle title="Pictures">
        <Button onClick={() => open(null)}>New picture</Button>
      </PageTitle>
      {error && <Notice tone="bad">{error}</Notice>}
      <Panel title={editing ? "Edit picture" : "New picture"}>
        <form onSubmit={save} className="space-y-4">
          <div className="overflow-x-auto rounded-lg border-4 border-neutral-800 bg-[#0b0b0c] p-2">
            <div
              className="cursor-crosshair touch-none"
              style={{ width: drawing.width * 24, maxWidth: drawing.width <= 80 ? "100%" : undefined }}
              onPointerDown={(event) => paint(event, true)}
              onPointerMove={(event) => paint(event, false)}
            >
              <Dots drawing={drawing} label={`Drawing, ${drawing.width} by ${drawing.height} dots`} />
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Drawing color">
            {COLOR_NAMES.map((label, index) => (
              <button
                key={label}
                type="button"
                title={label}
                aria-label={label}
                aria-pressed={color === index}
                onClick={() => setColor(index)}
                className={`size-9 rounded-full border-4 ${color === index ? "border-ink" : "border-transparent"}`}
                style={{ backgroundColor: DOT_COLORS[index] }}
              />
            ))}
            <span className="text-sm text-quiet">{COLOR_NAMES[color]}</span>
            <Button
              className="ml-auto"
              disabled={!history.length}
              onClick={() => {
                setFile(null);
                setDrawing(history[history.length - 1]);
                setHistory(history.slice(0, -1));
              }}
            >
              Undo
            </Button>
            <Button
              onClick={() => {
                setFile(null);
                change(blank(drawing.width, drawing.height));
              }}
            >
              Clear
            </Button>
          </div>
          <div className="grid gap-4 sm:grid-cols-3">
            <Field label="Name">
              {(id) => (
                <input
                  id={id}
                  required
                  maxLength={100}
                  className={fieldStyle}
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
              )}
            </Field>
            <Field label="Width in dots" hint="The sign is 80 wide. Wider pictures need a scroll effect.">
              {(id) => (
                <input
                  id={id}
                  type="number"
                  min={1}
                  max={255}
                  required
                  className={fieldStyle}
                  value={drawing.width}
                  onChange={(e) => {
                    const width = Number(e.target.value);
                    if (width < 1 || width > 255) return;
                    setFile(null);
                    change(resize(drawing, width));
                  }}
                />
              )}
            </Field>
            <Field label="Start from an image file" hint="Simple shapes on a dark background work best.">
              {(id) => (
                <input
                  id={id}
                  type="file"
                  accept="image/*"
                  className={fieldStyle}
                  onChange={(e) => {
                    const chosen = e.target.files?.[0];
                    if (!chosen) return;
                    setHistory([...history.slice(-49), drawing]);
                    setFile(chosen);
                    setNotice(null);
                    // Lets the person choose the same file again.
                    e.target.value = "";
                  }}
                />
              )}
            </Field>
          </div>
          {file && (
            <div className="grid items-end gap-4 sm:grid-cols-2">
              <Field label="Light a dot when it's at least this bright">
                {(id) => (
                  <input
                    id={id}
                    type="range"
                    min={1}
                    max={255}
                    className="w-full accent-accent"
                    value={brightness}
                    onChange={(e) => setBrightness(Number(e.target.value))}
                  />
                )}
              </Field>
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={oneColor} onChange={(e) => setOneColor(e.target.checked)} />
                Use only the drawing color
              </label>
            </div>
          )}
          <Button kind="main" type="submit">
            Save picture
          </Button>
          {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}
        </form>
      </Panel>
      <Panel title="Saved pictures">
        {data?.length === 0 && <p className="text-quiet">No saved pictures yet.</p>}
        <ul className="divide-y divide-line">
          {data?.map((picture) => (
            <li key={picture.id} className="flex flex-wrap items-center gap-4 py-3">
              <div className="max-w-60 rounded bg-[#0b0b0c] p-1" style={{ width: picture.width * 6 }}>
                <Dots drawing={picture} label={picture.name} />
              </div>
              <p className="min-w-0 flex-1 font-medium">{picture.name}</p>
              {asking === picture.id ? (
                <div className="flex gap-2">
                  <Button
                    kind="danger"
                    onClick={async () => {
                      setAsking(null);
                      try {
                        await remove(`/images/${picture.id}`);
                        if (editing === picture.id) open(null);
                        await reload();
                      } catch (problem) {
                        fail(problem);
                      }
                    }}
                  >
                    Delete {picture.name}
                  </Button>
                  <Button onClick={() => setAsking(null)}>Keep</Button>
                </div>
              ) : (
                <div className="flex gap-2">
                  <Button onClick={() => open(picture)}>Edit</Button>
                  <Button onClick={() => setAsking(picture.id)}>Delete</Button>
                </div>
              )}
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  );
}
