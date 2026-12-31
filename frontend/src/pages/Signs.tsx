import { type FormEvent, useState } from "react";
import { post, put, remove, type SendResult, type Sign, type SignInput, type TestCard, type TestResult } from "../api/client";
import { describeResult } from "../api/results";
import { useLoad } from "../api/useLoad";
import { Button, Field, fieldStyle, Notice, PageTitle, Panel } from "../components/ui";

const EMPTY: SignInput = { name: "", connection_type: "network", host: "", port: 10001, enabled: true };

function SignForm({ sign, onDone }: { sign: Sign | null; onDone: (saved: boolean) => void }) {
  const [form, setForm] = useState<SignInput>(
    sign
      ? {
          name: sign.name,
          connection_type: sign.connection_type,
          host: sign.host,
          port: sign.port,
          enabled: sign.enabled,
        }
      : EMPTY,
  );
  const [error, setError] = useState<string | null>(null);
  const change = (part: Partial<SignInput>) => setForm({ ...form, ...part });

  async function save(event: FormEvent) {
    event.preventDefault();
    const network = form.connection_type === "network";
    const data = { ...form, host: network ? form.host : null, port: network ? form.port : null };
    try {
      await (sign ? put(`/signs/${sign.id}`, data) : post("/signs", data));
      onDone(true);
    } catch (problem) {
      setError((problem as Error).message);
    }
  }

  return (
    <Panel title={sign ? `Edit ${sign.name}` : "Add sign"}>
      <form onSubmit={save} className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Name">
            {(id) => (
              <input
                id={id}
                required
                maxLength={100}
                className={fieldStyle}
                value={form.name}
                placeholder="Office sign"
                onChange={(e) => change({ name: e.target.value })}
              />
            )}
          </Field>
          <Field label="Connection">
            {(id) => (
              <select
                id={id}
                className={fieldStyle}
                value={form.connection_type}
                onChange={(e) => change({ connection_type: e.target.value as SignInput["connection_type"] })}
              >
                <option value="network">Network adapter</option>
                <option value="simulator">Simulator (for testing)</option>
              </select>
            )}
          </Field>
          {form.connection_type === "network" && (
            <>
              <Field label="IP address">
                {(id) => (
                  <input
                    id={id}
                    required
                    className={fieldStyle}
                    value={form.host ?? ""}
                    placeholder="192.168.1.59"
                    onChange={(e) => change({ host: e.target.value })}
                  />
                )}
              </Field>
              <Field label="Port">
                {(id) => (
                  <input
                    id={id}
                    required
                    type="number"
                    min={1}
                    max={65535}
                    className={fieldStyle}
                    value={form.port ?? ""}
                    onChange={(e) => change({ port: e.target.value ? Number(e.target.value) : null })}
                  />
                )}
              </Field>
            </>
          )}
        </div>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={form.enabled} onChange={(e) => change({ enabled: e.target.checked })} />
          Allow sending to this sign
        </label>
        {error && <Notice tone="bad">{error}</Notice>}
        <div className="flex gap-2">
          <Button kind="main" type="submit">
            Save
          </Button>
          <Button onClick={() => onDone(false)}>Cancel</Button>
        </div>
      </form>
    </Panel>
  );
}

function SignCard({
  sign,
  cards,
  onEdit,
  onChanged,
}: {
  sign: Sign;
  cards: TestCard[];
  onEdit: () => void;
  onChanged: () => void;
}) {
  const [cardKey, setCardKey] = useState("fonts");
  const card = cards.find((item) => item.key === cardKey);
  const [busy, setBusy] = useState<string | null>(null);
  const [asking, setAsking] = useState<"memory" | "delete" | null>(null);
  const [notice, setNotice] = useState<{ tone: "good" | "warn" | "bad"; text: string } | null>(null);

  async function run(label: string, work: () => Promise<void>) {
    setBusy(label);
    setNotice(null);
    setAsking(null);
    try {
      await work();
    } catch (problem) {
      setNotice({ tone: "bad", text: (problem as Error).message });
    }
    setBusy(null);
  }

  const test = () =>
    run("Testing...", async () => {
      const { result, error, info } = await post<TestResult>(`/signs/${sign.id}/test`);
      if (result === "confirmed") {
        const details = info
          ? ` Firmware ${info.firmware}, sign clock ${info.sign_time}, ${info.memory_free} of ${info.memory_total} bytes free.`
          : "";
        setNotice({ tone: "good", text: `The sign answered.${details}` });
      } else setNotice({ tone: result === "failed" ? "bad" : "warn", text: error ?? "" });
      onChanged();
    });

  const setUpMemory = () =>
    run("Setting up...", async () => {
      const { result, error } = await post<SendResult>(`/signs/${sign.id}/memory`, { confirm: true });
      if (result === "confirmed") setNotice({ tone: "good", text: "The sign's memory is ready. You can send pictures now." });
      else setNotice({ tone: result === "failed" ? "bad" : "warn", text: error ?? "" });
      onChanged();
    });

  const setClock = () =>
    run("Setting the clock...", async () => {
      const { result, error } = await post<SendResult>(`/signs/${sign.id}/clock`);
      if (result === "failed") setNotice({ tone: "bad", text: error ?? "" });
      else {
        // Reading the time back is the best proof that it was set.
        const { info } = await post<TestResult>(`/signs/${sign.id}/test`);
        if (info) setNotice({ tone: "good", text: `The sign's clock now says ${info.sign_time}.` });
        else setNotice({ tone: "warn", text: error ?? "The time was sent, but the sign didn't say what its clock shows." });
      }
      onChanged();
    });

  const sendCard = () =>
    run("Sending...", async () => {
      setNotice(describeResult(await post<SendResult>(`/signs/${sign.id}/test-cards/${cardKey}`), sign));
      onChanged();
    });

  const erase = () =>
    run("Deleting...", async () => {
      await remove(`/signs/${sign.id}`);
      onChanged();
    });

  return (
    <Panel title={sign.name}>
      <p className="text-sm text-quiet">
        {sign.connection_type === "network" ? `${sign.host}, port ${sign.port}` : "Simulator"}
        {sign.enabled ? "" : ". Sending is turned off."}
      </p>
      <div className="mt-4 flex flex-wrap gap-2">
        <Button kind="main" disabled={!!busy} onClick={test}>
          {busy ?? "Test connection"}
        </Button>
        <Button disabled={!!busy} onClick={onEdit}>
          Edit
        </Button>
        <Button disabled={!!busy || !sign.enabled} onClick={setClock}>
          Set clock
        </Button>
        <Button disabled={!!busy || !sign.enabled} onClick={() => setAsking("memory")}>
          {sign.memory_managed ? "Set up memory again" : "Set up memory"}
        </Button>
        <Button kind="danger" disabled={!!busy} onClick={() => setAsking("delete")}>
          Delete
        </Button>
      </div>
      {card && (
        <div className="mt-4 border-t border-line pt-4">
          <div className="flex items-end gap-2">
            <div className="flex-1">
              <Field label="Test card">
                {(id) => (
                  <select id={id} className={fieldStyle} value={cardKey} onChange={(e) => setCardKey(e.target.value)}>
                    {cards.map(({ key, title }) => (
                      <option key={key} value={key}>
                        {title}
                      </option>
                    ))}
                  </select>
                )}
              </Field>
            </div>
            <Button disabled={!!busy || !sign.enabled} onClick={() => {
                // Ask for the setup here instead of letting the sending fail.
                if (card.needs_memory && !sign.memory_managed) setAsking("memory");
                else void sendCard();
              }}
            >
              Send test card
            </Button>
          </div>
          <p className="mt-2 text-sm text-quiet">You should see: {card.look_for}</p>
        </div>
      )}
      <div className="mt-4 space-y-3">
        {asking === "memory" && (
          <Notice tone="warn">
            <p>
              This erases every message and picture stored on the sign and makes room for the app's own. It can't be
              undone. Pictures and playlists need this, and they erase the sign's memory again each time they start.
            </p>
            <div className="mt-3 flex gap-2">
              <Button kind="danger" onClick={setUpMemory}>
                Erase and set up
              </Button>
              <Button onClick={() => setAsking(null)}>Cancel</Button>
            </div>
          </Notice>
        )}
        {asking === "delete" && (
          <Notice tone="warn">
            <p>Remove {sign.name} from the app? The sign keeps showing its last message.</p>
            <div className="mt-3 flex gap-2">
              <Button kind="danger" onClick={erase}>
                Delete sign
              </Button>
              <Button onClick={() => setAsking(null)}>Cancel</Button>
            </div>
          </Notice>
        )}
        {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}
      </div>
    </Panel>
  );
}

export function Signs() {
  const { data, error, reload } = useLoad<Sign[]>("/signs");
  const cards = useLoad<TestCard[]>("/signs/test-cards");
  const [editing, setEditing] = useState<Sign | "new" | null>(null);

  return (
    <div className="space-y-6">
      <PageTitle title="Signs">
        <Button kind="main" onClick={() => setEditing("new")}>
          Add sign
        </Button>
      </PageTitle>
      {error && <Notice tone="bad">{error}</Notice>}
      {editing && (
        <SignForm
          key={editing === "new" ? "new" : editing.id}
          sign={editing === "new" ? null : editing}
          onDone={(saved) => {
            setEditing(null);
            if (saved) void reload();
          }}
        />
      )}
      {data?.length === 0 && !editing && <p className="text-quiet">No signs yet.</p>}
      <div className="grid gap-4 xl:grid-cols-2">
        {data?.map((sign) => (
          <SignCard key={sign.id} sign={sign} cards={cards.data ?? []} onEdit={() => setEditing(sign)} onChanged={reload} />
        ))}
      </div>
    </div>
  );
}
