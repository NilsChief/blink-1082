import { type FormEvent, useState } from "react";
import { type Alert, type AlertInput, post, type Sign } from "../api/client";
import type { NoticeText } from "../api/results";
import { useLoad } from "../api/useLoad";
import { EffectChoice } from "../components/EffectChoice";
import { Choice, COLORS } from "../components/PartEditor";
import { TextPreview } from "../components/TextPreview";
import { Button, Field, fieldStyle, Notice, PageTitle, Panel } from "../components/ui";

const EMPTY: AlertInput = {
  text: "",
  sign_id: null,
  color: "red",
  display_mode: "rotate",
  minutes: 10,
  beep: true,
};

const time = (value: string) => new Date(value).toLocaleString([], { dateStyle: "short", timeStyle: "short" });

function example() {
  return `rest_command:
  sign_alert:
    url: "${window.location.origin}/api/alerts"
    method: post
    content_type: "application/json"
    payload: '{"text": {{ message | to_json }}, "minutes": 5, "beep": true, "source": "Home Assistant"}'
  sign_alert_clear:
    url: "${window.location.origin}/api/alerts/clear"
    method: post`;
}

export function Alerts() {
  const alerts = useLoad<Alert[]>("/alerts", 5_000);
  const signs = useLoad<Sign[]>("/signs");
  const [form, setForm] = useState(EMPTY);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<NoticeText | null>(null);
  const change = (part: Partial<AlertInput>) => setForm({ ...form, ...part });
  const error = alerts.error ?? signs.error;
  const active = alerts.data?.filter((alert) => alert.state === "active") ?? [];
  const ended = alerts.data?.filter((alert) => alert.state === "ended").slice(0, 10) ?? [];
  const signName = (id: number) => signs.data?.find((sign) => sign.id === id)?.name ?? "";

  async function run(work: () => Promise<void>) {
    setBusy(true);
    setNotice(null);
    try {
      await work();
      await alerts.reload();
    } catch (problem) {
      setNotice({ tone: "bad", text: (problem as Error).message });
    }
    setBusy(false);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void run(async () => {
      const { text, cut } = await post<{ text: string; cut: boolean }>("/alerts", form);
      setNotice(
        cut
          ? { tone: "warn", text: `The sign has no room for the whole text. It shows: ${text}` }
          : { tone: "good", text: "The alert is on its way. The Update log shows if the sign confirmed it." },
      );
    });
  }

  return (
    <div className="space-y-6">
      <PageTitle title="Alerts" />
      <p className="text-quiet">
        An alert takes over the sign, even in quiet hours. When it ends, the sign goes back to what it showed before.
      </p>
      {error && <Notice tone="bad">{error}</Notice>}
      <Panel title="New alert">
        <form onSubmit={submit} className="space-y-4">
          <TextPreview
            text={form.text}
            style={{ color: form.color, font: "seven", effect: form.display_mode, speed: 4 }}
          />
          <Field label="Text" hint="Up to about 115 characters fit.">
            {(id) => (
              <input
                id={id}
                required
                maxLength={120}
                className={fieldStyle}
                value={form.text}
                placeholder="Garage door is open"
                onChange={(e) => change({ text: e.target.value })}
              />
            )}
          </Field>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Choice label="Color" options={COLORS} value={form.color} onChange={(color) => change({ color })} />
            <EffectChoice value={form.display_mode} onChange={(display_mode) => change({ display_mode })} />
            <Field label="Ends after (minutes)">
              {(id) => (
                <input
                  id={id}
                  required
                  type="number"
                  min={1}
                  max={1440}
                  className={fieldStyle}
                  value={form.minutes || ""}
                  onChange={(e) => change({ minutes: Number(e.target.value) })}
                />
              )}
            </Field>
            <Field label="Show on">
              {(id) => (
                <select
                  id={id}
                  className={fieldStyle}
                  value={form.sign_id ?? ""}
                  onChange={(e) => change({ sign_id: e.target.value ? Number(e.target.value) : null })}
                >
                  <option value="">Every sign</option>
                  {signs.data?.map((sign) => (
                    <option key={sign.id} value={sign.id}>
                      {sign.name}
                    </option>
                  ))}
                </select>
              )}
            </Field>
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={form.beep} onChange={(e) => change({ beep: e.target.checked })} />
            Beep three times, except in quiet hours
          </label>
          <Button kind="main" type="submit" disabled={busy}>
            Show alert
          </Button>
          {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}
        </form>
      </Panel>
      <Panel title="Active alerts">
        {active.length === 0 && <p className="text-quiet">No alert is active.</p>}
        <ul className="divide-y divide-line">
          {active.map((alert) => (
            <li key={alert.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <div className="min-w-0 flex-1">
                <p className="font-medium break-words">{alert.text}</p>
                <p className="text-sm text-quiet">
                  {signName(alert.sign_id)}, from {alert.source}, ends {time(alert.expires_at)}
                </p>
              </div>
              <Button disabled={busy} onClick={() => run(() => post(`/alerts/${alert.id}/clear`))}>
                End now
              </Button>
            </li>
          ))}
        </ul>
        {active.length > 1 && (
          <p className="mt-2 text-sm text-quiet">Each sign shows its newest alert, then goes back to the one before.</p>
        )}
      </Panel>
      {ended.length > 0 && (
        <Panel title="Earlier alerts">
          <ul className="divide-y divide-line">
            {ended.map((alert) => (
              <li key={alert.id} className="py-2">
                <p className="break-words">{alert.text}</p>
                <p className="text-sm text-quiet">
                  {signName(alert.sign_id)}, from {alert.source}, {time(alert.created_at)}
                </p>
              </li>
            ))}
          </ul>
        </Panel>
      )}
      <Panel title="Alerts from Home Assistant">
        <p>
          Add this to configuration.yaml and restart Home Assistant. Then call rest_command.sign_alert with a message in
          any automation. Alexa can start it through a Home Assistant script.
        </p>
        <pre className="mt-3 overflow-x-auto rounded-lg border border-line bg-field p-3 text-sm">{example()}</pre>
      </Panel>
    </div>
  );
}
