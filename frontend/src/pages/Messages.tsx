import { type FormEvent, useEffect, useState } from "react";
import { Link } from "react-router";
import {
  type Message,
  type MessageInput,
  post,
  put,
  remove,
  type Picture,
  type SendResult,
  type Sign,
  type TextPart,
} from "../api/client";
import { describeResult, type NoticeText } from "../api/results";
import { useLoad } from "../api/useLoad";
import { Button, Field, fieldStyle, Notice, PageTitle, Panel } from "../components/ui";
import { PartEditor } from "../components/PartEditor";
import { EFFECTS } from "../preview/effects";
import { LedPreview } from "../preview/LedPreview";

const NEW_TEXT: TextPart = { type: "text", text: "", color: "green", font: "seven", width: "normal", flash: false };
const EMPTY: MessageInput = { name: "", parts: [NEW_TEXT], display_mode: "rotate", speed: 4, sound: null };
// One shared empty list, so that the preview does not restart while pictures load.
const NO_PICTURES: Picture[] = [];
const SPEEDS = ["", "1, slowest", "2", "3", "4, normal", "5, fastest"];

function summary(message: Message, pictures: Picture[]) {
  return message.parts
    .map((part) =>
      part.type === "text"
        ? part.text
        : `[${pictures.find((picture) => picture.id === part.image_id)?.name ?? "missing picture"}]`,
    )
    .join("");
}

export function Messages() {
  const messages = useLoad<Message[]>("/messages");
  const signs = useLoad<Sign[]>("/signs");
  const images = useLoad<Picture[]>("/images");
  const [editing, setEditing] = useState<number | null>(null);
  const [form, setForm] = useState(EMPTY);
  const [preview, setPreview] = useState<{ codes: number[][]; warnings: string[] }>({ codes: [], warnings: [] });
  const [signId, setSignId] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState<number | null>(null);
  const [notice, setNotice] = useState<NoticeText | null>(null);

  const available = signs.data?.filter((sign) => sign.enabled) ?? [];
  const sign = available.find((item) => item.id === signId) ?? available[0];
  const pictures = images.data ?? NO_PICTURES;
  const letters = form.parts.reduce((sum, part) => sum + (part.type === "text" ? part.text.length : 0), 0);
  const change = (part: Partial<MessageInput>) => setForm({ ...form, ...part });

  // The server decides how text looks on the sign, so the preview can't disagree with it.
  useEffect(() => {
    let current = true;
    const timer = setTimeout(async () => {
      try {
        const next = await post<typeof preview>("/preview", { parts: form.parts });
        if (current) setPreview(next);
      } catch (problem) {
        if (current) setNotice({ tone: "bad", text: (problem as Error).message });
      }
    }, 150);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [form.parts]);

  function open(message: Message | null) {
    setEditing(message?.id ?? null);
    setNotice(null);
    setForm(
      message
        ? {
            name: message.name,
            parts: message.parts,
            display_mode: message.display_mode,
            speed: message.speed,
            sound: message.sound,
          }
        : EMPTY,
    );
  }

  async function run(work: () => Promise<void>) {
    setBusy(true);
    setNotice(null);
    try {
      await work();
    } catch (problem) {
      setNotice({ tone: "bad", text: (problem as Error).message });
    }
    setBusy(false);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const button = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null;
    const alsoSend = button?.value === "send";
    void run(async () => {
      const saved = await (editing
        ? put<Message>(`/messages/${editing}`, form)
        : post<Message>("/messages", form));
      setEditing(saved.id);
      setForm({ ...form, name: saved.name });
      void messages.reload();
      if (alsoSend && sign) await send(saved.id);
      else setNotice({ tone: "good", text: "Saved." });
    });
  }

  async function send(id: number) {
    if (!sign) return;
    const result = await post<SendResult>(`/messages/${id}/send`, { sign_id: sign.id });
    setNotice(describeResult(result, sign));
  }

  const error = messages.error ?? signs.error ?? images.error;
  return (
    <div className="space-y-6">
      <PageTitle title="Messages">
        <Button onClick={() => open(null)}>New message</Button>
      </PageTitle>
      {error && <Notice tone="bad">{error}</Notice>}
      <Panel title={editing ? "Edit message" : "New message"}>
        <form onSubmit={submit} className="space-y-4">
          {/* Stays in view while the parts below are edited. */}
          <div className="sticky top-0 z-10 bg-panel py-2">
            <LedPreview
              parts={form.parts}
              codes={preview.codes}
              pictures={pictures}
              mode={form.display_mode}
              speed={form.speed}
            />
          </div>
          {form.parts.map((part, index) => (
            <PartEditor
              key={index}
              part={part}
              number={index + 1}
              count={form.parts.length}
              pictures={pictures}
              onChange={(next) => change({ parts: form.parts.with(index, next) })}
              onRemove={() => change({ parts: form.parts.toSpliced(index, 1) })}
              onMove={(step) => change({ parts: form.parts.toSpliced(index, 1).toSpliced(index + step, 0, part) })}
            />
          ))}
          <div className="flex flex-wrap items-center gap-2">
            <Button
              disabled={form.parts.length >= 20}
              onClick={() => {
                const last = form.parts.findLast((part) => part.type === "text") ?? NEW_TEXT;
                change({ parts: [...form.parts, { ...last, text: "" }] });
              }}
            >
              Add text in another style
            </Button>
            <Button
              disabled={!pictures.length || form.parts.length >= 20}
              onClick={() => change({ parts: [...form.parts, { type: "picture", image_id: pictures[0].id }] })}
            >
              Add picture
            </Button>
            <span className="text-sm text-quiet">
              {letters} of 500 characters.{" "}
              {!pictures.length && (
                <>
                  Make a picture on the{" "}
                  <Link to="/pictures" className="underline">
                    Pictures
                  </Link>{" "}
                  page first.
                </>
              )}
            </span>
          </div>
          {preview.warnings.length > 0 && (
            <Notice tone="warn">
              {preview.warnings.map((warning) => (
                <p key={warning}>{warning}</p>
              ))}
            </Notice>
          )}
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Field label="Effect">
              {(id) => (
                <select
                  id={id}
                  className={fieldStyle}
                  value={form.display_mode}
                  onChange={(e) => change({ display_mode: e.target.value })}
                >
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
            <Field label="Speed">
              {(id) => (
                <select
                  id={id}
                  className={fieldStyle}
                  value={form.speed}
                  onChange={(e) => change({ speed: Number(e.target.value) })}
                >
                  {[1, 2, 3, 4, 5].map((speed) => (
                    <option key={speed} value={speed}>
                      {SPEEDS[speed]}
                    </option>
                  ))}
                </select>
              )}
            </Field>
            <Field label="Beep when sent">
              {(id) => (
                <select
                  id={id}
                  className={fieldStyle}
                  value={form.sound ?? ""}
                  onChange={(e) => change({ sound: e.target.value || null })}
                >
                  <option value="">No sound</option>
                  <option value="short">Three short beeps</option>
                  <option value="long">One long beep</option>
                </select>
              )}
            </Field>
            <Field label="Name (optional)">
              {(id) => (
                <input
                  id={id}
                  maxLength={100}
                  className={fieldStyle}
                  value={form.name}
                  onChange={(e) => change({ name: e.target.value })}
                />
              )}
            </Field>
          </div>
          <div className="flex flex-wrap items-end gap-3">
            {available.length > 1 && (
              <div className="w-56">
                <Field label="Send to">
                  {(id) => (
                    <select
                      id={id}
                      className={fieldStyle}
                      value={sign?.id}
                      onChange={(e) => setSignId(Number(e.target.value))}
                    >
                      {available.map((item) => (
                        <option key={item.id} value={item.id}>
                          {item.name}
                        </option>
                      ))}
                    </select>
                  )}
                </Field>
              </div>
            )}
            <Button kind="main" type="submit" value="send" disabled={busy || !sign}>
              {busy ? "Working..." : sign ? `Save and send to ${sign.name}` : "Add a sign to send"}
            </Button>
            <Button type="submit" value="save" disabled={busy}>
              Save only
            </Button>
          </div>
          {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}
        </form>
      </Panel>
      <Panel title="Saved messages">
        {messages.data?.length === 0 && <p className="text-quiet">No saved messages yet.</p>}
        <ul className="divide-y divide-line">
          {messages.data?.map((message) => (
            <li key={message.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <div className="min-w-0 flex-1">
                <p className="font-medium">{message.name}</p>
                <p className="truncate text-sm text-quiet">{summary(message, pictures)}</p>
              </div>
              <div className="flex gap-2">
                {asking === message.id ? (
                  <>
                    <Button
                      kind="danger"
                      onClick={() =>
                        run(async () => {
                          await remove(`/messages/${message.id}`);
                          setAsking(null);
                          if (editing === message.id) open(null);
                          await messages.reload();
                        })
                      }
                    >
                      Delete {message.name}
                    </Button>
                    <Button onClick={() => setAsking(null)}>Keep</Button>
                  </>
                ) : (
                  <>
                    <Button onClick={() => open(message)}>Edit</Button>
                    <Button disabled={busy || !sign} onClick={() => run(() => send(message.id))}>
                      Send
                    </Button>
                    <Button onClick={() => setAsking(message.id)}>Delete</Button>
                  </>
                )}
              </div>
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  );
}
