import { type FormEvent, useEffect, useState } from "react";
import {
  type Appearance,
  type DatabaseLocation,
  type DatabaseState,
  get,
  post,
  put,
} from "../api/client";
import { useLoad } from "../api/useLoad";
import { applyAppearance, DEFAULT_APPEARANCE } from "../appearance";
import { Button, Field, fieldStyle, Notice, PageTitle, Panel } from "../components/ui";

type Message = { tone: "good" | "bad"; text: string } | null;

function AppearancePanel({ saved, onSaved }: { saved: Appearance; onSaved: (next: Appearance) => void }) {
  const [form, setForm] = useState(saved);
  const [notice, setNotice] = useState<Message>(null);

  // Show changes at once, and put the saved colors back when leaving without saving.
  useEffect(() => applyAppearance(form), [form]);
  useEffect(() => () => applyAppearance(saved), [saved]);

  const change = (part: Partial<Appearance>) => setForm({ ...form, ...part });

  async function save(event: FormEvent) {
    event.preventDefault();
    try {
      const next = await put<Appearance>("/settings", form);
      onSaved(next);
      setNotice({ tone: "good", text: "Saved for everyone who uses this app." });
    } catch (problem) {
      setNotice({ tone: "bad", text: (problem as Error).message });
    }
  }

  return (
    <Panel title="Appearance">
      <form onSubmit={save} className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Field label="App name">
            {(id) => (
              <input
                id={id}
                required
                maxLength={40}
                className={fieldStyle}
                value={form.app_name}
                onChange={(e) => change({ app_name: e.target.value })}
              />
            )}
          </Field>
          <Field label="Theme">
            {(id) => (
              <select
                id={id}
                className={fieldStyle}
                value={form.theme}
                onChange={(e) => {
                  const theme = e.target.value as Appearance["theme"];
                  // Keep the text readable by switching to a background that suits the theme.
                  change({ theme, background_color: theme === "dark" ? "#111827" : "#f8fafc" });
                }}
              >
                <option value="dark">Dark</option>
                <option value="light">Light</option>
              </select>
            )}
          </Field>
          <Field label="Accent color">
            {(id) => (
              <input
                id={id}
                type="color"
                className={`${fieldStyle} h-10.5 p-1`}
                value={form.accent_color}
                onChange={(e) => change({ accent_color: e.target.value })}
              />
            )}
          </Field>
          <Field label="Background color">
            {(id) => (
              <input
                id={id}
                type="color"
                className={`${fieldStyle} h-10.5 p-1`}
                value={form.background_color}
                onChange={(e) => change({ background_color: e.target.value })}
              />
            )}
          </Field>
          <Field label="Keep the update log for (days)">
            {(id) => (
              <input
                id={id}
                type="number"
                min={1}
                max={3650}
                required
                className={fieldStyle}
                value={form.log_retention_days || ""}
                onChange={(e) => change({ log_retention_days: Number(e.target.value) })}
              />
            )}
          </Field>
        </div>
        <div className="flex gap-2">
          <Button kind="main" type="submit">
            Save
          </Button>
          <Button onClick={() => setForm({ ...DEFAULT_APPEARANCE, log_retention_days: form.log_retention_days })}>
            Reset colors and name
          </Button>
        </div>
        {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}
      </form>
    </Panel>
  );
}

function DatabasePanel({ onChanged }: { onChanged: () => void }) {
  const [state, setState] = useState<DatabaseState | null>(null);
  const [form, setForm] = useState<DatabaseLocation>({ host: "", port: 3306, name: "", user: "" });
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Message>(null);

  async function load() {
    try {
      const next = await get<DatabaseState>("/admin/database");
      setState(next);
      setForm({ host: next.host, port: next.port, name: next.name, user: next.user });
      setPassword("");
    } catch (problem) {
      setNotice({ tone: "bad", text: (problem as Error).message });
    }
  }
  useEffect(() => void load(), []);

  async function run(save: boolean) {
    setBusy(true);
    setNotice(null);
    const data = { ...form, password: password || null };
    try {
      if (save) {
        const { version } = await put<{ version: string }>("/admin/database", data);
        await load();
        setNotice({ tone: "good", text: `Now using MariaDB ${version} at ${form.host}.` });
        onChanged();
      } else {
        const answer = await post<{ ok: boolean; version?: string; problem?: string }>("/admin/database/test", data);
        setNotice(
          answer.ok
            ? { tone: "good", text: `It works. MariaDB ${answer.version}. Nothing has been changed yet.` }
            : { tone: "bad", text: answer.problem ?? "" },
        );
      }
    } catch (problem) {
      setNotice({ tone: "bad", text: (problem as Error).message });
    }
    setBusy(false);
  }

  const text = (key: "host" | "name" | "user", label: string) => (
    <Field label={label}>
      {(id) => (
        <input
          id={id}
          required
          className={fieldStyle}
          value={form[key]}
          onChange={(e) => setForm({ ...form, [key]: e.target.value })}
        />
      )}
    </Field>
  );

  return (
    <Panel title="Database">
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void run(true);
        }}
        className="space-y-4"
      >
        {state?.problem && <Notice tone="bad">{state.problem}</Notice>}
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {text("host", "Server address")}
          <Field label="Port">
            {(id) => (
              <input
                id={id}
                type="number"
                min={1}
                max={65535}
                required
                className={fieldStyle}
                value={form.port || ""}
                onChange={(e) => setForm({ ...form, port: Number(e.target.value) })}
              />
            )}
          </Field>
          {text("name", "Database name")}
          {text("user", "User")}
          <Field label="Password">
            {(id) => (
              <input
                id={id}
                type="password"
                autoComplete="new-password"
                className={fieldStyle}
                value={password}
                placeholder={state?.has_password ? "Saved. Leave empty to keep it" : ""}
                onChange={(e) => setPassword(e.target.value)}
              />
            )}
          </Field>
        </div>
        <p className="text-sm text-quiet">
          Changing this does not move your data. Run the SQL file on the new server first.
        </p>
        <div className="flex gap-2">
          <Button kind="main" type="submit" disabled={busy}>
            {busy ? "Working..." : "Test and switch"}
          </Button>
          <Button disabled={busy} onClick={() => run(false)}>
            Test only
          </Button>
        </div>
        {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}
      </form>
    </Panel>
  );
}

function SystemPanel() {
  const { data, error } = useLoad<Record<"version" | "python" | "time_zone" | "server_time", string>>("/admin/system");
  return (
    <Panel title="System">
      {error && <Notice tone="bad">{error}</Notice>}
      {data && (
        <dl className="grid grid-cols-[max-content_1fr] gap-x-6 gap-y-2 text-sm">
          <dt className="text-quiet">App version</dt>
          <dd>{data.version}</dd>
          <dt className="text-quiet">Python</dt>
          <dd>{data.python}</dd>
          <dt className="text-quiet">Server time</dt>
          <dd>
            {data.server_time} ({data.time_zone})
          </dd>
        </dl>
      )}
    </Panel>
  );
}

export function Admin({
  appearance,
  onAppearance,
  onDatabase,
}: {
  appearance: Appearance | null;
  onAppearance: (next: Appearance) => void;
  onDatabase: () => void;
}) {
  return (
    <div className="space-y-6">
      <PageTitle title="Admin" />
      {appearance && <AppearancePanel saved={appearance} onSaved={onAppearance} />}
      <DatabasePanel onChanged={onDatabase} />
      <SystemPanel />
    </div>
  );
}
