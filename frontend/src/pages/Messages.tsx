import { type FormEvent, useEffect, useState } from "react";
import {
  type Message,
  type MessageInput,
  post,
  put,
  remove,
  type SendResult,
  type Sign,
} from "../api/client";
import { useLoad } from "../api/useLoad";
import { Button, Field, fieldStyle, Notice, PageTitle, Panel } from "../components/ui";
import { LED_COLORS, LedPreview } from "../preview/LedPreview";

const EMPTY: MessageInput = { name: "", text: "", color: "green", display_mode: "rotate", speed: 4 };
const MODES = { rotate: "Scroll", hold: "Hold still", flash: "Flash" };
const SPEEDS = ["", "1, slowest", "2", "3", "4, normal", "5, fastest"];

function describe(result: SendResult, sign: Sign) {
  if (result.result === "confirmed") return { tone: "good" as const, text: `${sign.name} confirmed the message.` };
  if (result.result === "sent_unconfirmed")
    return { tone: "warn" as const, text: `Sent to ${sign.name}. ${result.error}` };
  if (result.result === "info") return { tone: "warn" as const, text: result.error ?? "" };
  const more = result.retrying ? " The app will keep trying in the background." : "";
  return { tone: "bad" as const, text: `${result.error}${more}` };
}

export function Messages() {
  const messages = useLoad<Message[]>("/messages");
  const signs = useLoad<Sign[]>("/signs");
  const [editing, setEditing] = useState<number | null>(null);
  const [form, setForm] = useState(EMPTY);
  const [preview, setPreview] = useState<{ text: string; warnings: string[] }>({ text: "", warnings: [] });
  const [signId, setSignId] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState<number | null>(null);
  const [notice, setNotice] = useState<{ tone: "good" | "warn" | "bad"; text: string } | null>(null);

  const available = signs.data?.filter((sign) => sign.enabled) ?? [];
  const sign = available.find((item) => item.id === signId) ?? available[0];
  const change = (part: Partial<MessageInput>) => setForm({ ...form, ...part });

  // The server decides how text looks on the sign, so the preview can't disagree with it.
  useEffect(() => {
    let current = true;
    const timer = setTimeout(async () => {
      try {
        const next = await post<typeof preview>("/preview", { text: form.text });
        if (current) setPreview(next);
      } catch (problem) {
        if (current) setNotice({ tone: "bad", text: (problem as Error).message });
      }
    }, 150);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [form.text]);

  function open(message: Message | null) {
    setEditing(message?.id ?? null);
    setNotice(null);
    setForm(
      message
        ? {
            name: message.name,
            text: message.text,
            color: message.color,
            display_mode: message.display_mode,
            speed: message.speed,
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
      const data = { ...form, name: form.name.trim() || form.text.trim().slice(0, 40) || "Untitled" };
      const saved = await (editing
        ? put<Message>(`/messages/${editing}`, data)
        : post<Message>("/messages", data));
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
    setNotice(describe(result, sign));
  }

  const error = messages.error ?? signs.error;
  return (
    <div className="space-y-6">
      <PageTitle title="Messages">
        <Button onClick={() => open(null)}>New message</Button>
      </PageTitle>
      {error && <Notice tone="bad">{error}</Notice>}
      <Panel title={editing ? "Edit message" : "New message"}>
        <form onSubmit={submit} className="space-y-4">
          <LedPreview text={preview.text} color={form.color} mode={form.display_mode} speed={form.speed} />
          <p className="text-sm text-quiet">The font and speed are close to the sign's, not exact.</p>
          <Field label="Text" hint={`${form.text.length} of 500 characters`}>
            {(id) => (
              <textarea
                id={id}
                required
                rows={2}
                maxLength={500}
                className={fieldStyle}
                value={form.text}
                onChange={(e) => change({ text: e.target.value })}
              />
            )}
          </Field>
          {preview.warnings.length > 0 && (
            <Notice tone="warn">
              {preview.warnings.map((warning) => (
                <p key={warning}>{warning}</p>
              ))}
            </Notice>
          )}
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Field label="Color">
              {(id) => (
                <select
                  id={id}
                  className={fieldStyle}
                  value={form.color}
                  onChange={(e) => change({ color: e.target.value })}
                >
                  {Object.entries(LED_COLORS).map(([key, { label }]) => (
                    <option key={key} value={key}>
                      {label}
                    </option>
                  ))}
                </select>
              )}
            </Field>
            <Field label="Effect">
              {(id) => (
                <select
                  id={id}
                  className={fieldStyle}
                  value={form.display_mode}
                  onChange={(e) => change({ display_mode: e.target.value })}
                >
                  {Object.entries(MODES).map(([key, label]) => (
                    <option key={key} value={key}>
                      {label}
                    </option>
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
                <p className="truncate text-sm text-quiet">{message.text}</p>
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
