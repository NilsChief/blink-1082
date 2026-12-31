import { type FormEvent, useState } from "react";
import {
  type Playlist,
  post,
  put,
  remove,
  type Schedule,
  type ScheduleAction,
  type ScheduleInput,
  type Sign,
} from "../api/client";
import { useLoad } from "../api/useLoad";
import { Choice } from "../components/PartEditor";
import { Button, Field, fieldStyle, Notice, PageTitle, Panel } from "../components/ui";

const DAYS = { mon: "Mon", tue: "Tue", wed: "Wed", thu: "Thu", fri: "Fri", sat: "Sat", sun: "Sun" };
const ALL_DAYS = Object.keys(DAYS);
const ACTIONS: Record<ScheduleAction, string> = {
  activate_playlist: "Start a playlist",
  quiet_hours: "Quiet hours",
  clock_sync: "Set the sign's clock",
};
const EXPLAIN: Record<ScheduleAction, string> = {
  activate_playlist: "Starts the playlist at this time. When it ends, the sign goes back to the playlist that played before, or goes dark. Without an end time, it plays until another one starts or you stop it.",
  quiet_hours: "The sign stays dark, except for alerts. The hours can run past midnight and count for the day they begin.",
  clock_sync: "Copies the server's time to the sign. Playlists with a clock already do this by themselves.",
};

const short = (value: string) =>
  new Date(`2000-01-01T${value}`).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });

function describe(schedule: Schedule) {
  const days =
    schedule.days.length === 7
      ? "Every day"
      : ALL_DAYS.filter((day) => schedule.days.includes(day))
          .map((day) => DAYS[day as keyof typeof DAYS])
          .join(", ");
  const until = schedule.end_time ? ` to ${short(schedule.end_time)}` : "";
  return `${days}, ${short(schedule.start_time)}${until}`;
}

function ScheduleForm({
  schedule,
  signs,
  onDone,
}: {
  schedule: Schedule | null;
  signs: Sign[];
  onDone: (saved: boolean) => void;
}) {
  const [form, setForm] = useState<ScheduleInput>(
    schedule ?? {
      sign_id: signs[0].id,
      name: "",
      action: "activate_playlist",
      playlist_id: null,
      days: ALL_DAYS,
      start_time: "08:00",
      end_time: null,
      enabled: true,
    },
  );
  const playlists = useLoad<Playlist[]>(`/signs/${form.sign_id}/playlists`);
  const [error, setError] = useState<string | null>(null);
  const change = (part: Partial<ScheduleInput>) => setForm({ ...form, ...part });
  const playlist = playlists.data?.find((item) => item.id === form.playlist_id) ?? playlists.data?.[0];
  const starts = form.action === "activate_playlist";

  async function save(event: FormEvent) {
    event.preventDefault();
    const name = form.name.trim() || (starts && playlist ? `Start ${playlist.name}` : ACTIONS[form.action]);
    const data = { ...form, name, playlist_id: starts ? (playlist?.id ?? null) : null };
    try {
      await (schedule ? put(`/schedules/${schedule.id}`, data) : post("/schedules", data));
      onDone(true);
    } catch (problem) {
      setError((problem as Error).message);
    }
  }

  return (
    <Panel title={schedule ? `Edit ${schedule.name}` : "New schedule"}>
      <form onSubmit={save} className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <Choice
            label="What happens"
            options={ACTIONS}
            value={form.action}
            onChange={(action) =>
              change({
                action: action as ScheduleAction,
                start_time: action === "quiet_hours" ? "22:00" : form.start_time,
                end_time: action === "quiet_hours" ? (form.end_time ?? "07:00") : null,
              })
            }
          />
          <Choice
            label="Sign"
            options={Object.fromEntries(signs.map((sign) => [sign.id, sign.name]))}
            value={String(form.sign_id)}
            onChange={(id) => change({ sign_id: Number(id), playlist_id: null })}
          />
          {starts && playlist && (
            <Choice
              label="Playlist"
              options={Object.fromEntries(playlists.data?.map((item) => [item.id, item.name]) ?? [])}
              value={String(playlist.id)}
              onChange={(id) => change({ playlist_id: Number(id) })}
            />
          )}
          <Field label={form.action === "clock_sync" ? "Time" : "Starts at"}>
            {(id) => (
              <input
                id={id}
                required
                type="time"
                className={fieldStyle}
                value={form.start_time.slice(0, 5)}
                onChange={(e) => change({ start_time: e.target.value })}
              />
            )}
          </Field>
          {form.action !== "clock_sync" && (
            <Field label={starts ? "Ends at (optional)" : "Ends at"}>
              {(id) => (
                <input
                  id={id}
                  required={!starts}
                  type="time"
                  className={fieldStyle}
                  value={form.end_time?.slice(0, 5) ?? ""}
                  onChange={(e) => change({ end_time: e.target.value || null })}
                />
              )}
            </Field>
          )}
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
        <p className="text-sm text-quiet">{EXPLAIN[form.action]}</p>
        {starts && playlists.data?.length === 0 && (
          <Notice tone="warn">This sign has no playlist yet. Make one on the Playlists page first.</Notice>
        )}
        <fieldset>
          <legend className="mb-1 text-sm font-medium">Days</legend>
          <div className="flex flex-wrap gap-2">
            {Object.entries(DAYS).map(([day, label]) => {
              const on = form.days.includes(day);
              return (
                <Button
                  key={day}
                  kind={on ? "main" : "plain"}
                  aria-pressed={on}
                  onClick={() => change({ days: on ? form.days.filter((item) => item !== day) : [...form.days, day] })}
                >
                  {label}
                </Button>
              );
            })}
          </div>
        </fieldset>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={form.enabled} onChange={(e) => change({ enabled: e.target.checked })} />
          Turned on
        </label>
        {error && <Notice tone="bad">{error}</Notice>}
        <div className="flex gap-2">
          <Button kind="main" type="submit" disabled={!form.days.length || (starts && !playlist)}>
            Save
          </Button>
          <Button onClick={() => onDone(false)}>Cancel</Button>
        </div>
      </form>
    </Panel>
  );
}

export function Schedules() {
  const schedules = useLoad<Schedule[]>("/schedules");
  const signs = useLoad<Sign[]>("/signs");
  const server = useLoad<{ time: string }>("/health", 15_000);
  const [editing, setEditing] = useState<Schedule | "new" | null>(null);
  const [asking, setAsking] = useState<number | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const error = schedules.error ?? signs.error ?? problem;
  const signName = (id: number) => signs.data?.find((sign) => sign.id === id)?.name ?? "";

  async function run(work: Promise<unknown>) {
    setProblem(null);
    setAsking(null);
    try {
      await work;
      await schedules.reload();
    } catch (failure) {
      setProblem((failure as Error).message);
    }
  }

  return (
    <div className="space-y-6">
      <PageTitle title="Schedules">
        <Button kind="main" disabled={!signs.data?.length} onClick={() => setEditing("new")}>
          New schedule
        </Button>
      </PageTitle>
      <p className="text-quiet">
        Start playlists by the clock and keep signs dark at night.
        {server.data && ` The server's clock says ${short(server.data.time)}. If that's wrong, set TZ in the .env file.`}
      </p>
      {error && <Notice tone="bad">{error}</Notice>}
      {signs.data?.length === 0 && <p>Add a sign first.</p>}
      {editing && signs.data && (
        <ScheduleForm
          key={editing === "new" ? "new" : editing.id}
          schedule={editing === "new" ? null : editing}
          signs={signs.data}
          onDone={(saved) => {
            setEditing(null);
            if (saved) void schedules.reload();
          }}
        />
      )}
      <Panel>
        {schedules.data?.length === 0 && <p className="text-quiet">No schedules yet.</p>}
        <ul className="divide-y divide-line">
          {schedules.data?.map((schedule) => (
            <li key={schedule.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <div className="min-w-0 flex-1">
                <p className="font-medium">
                  {schedule.name}
                  {!schedule.enabled && <span className="text-quiet"> (turned off)</span>}
                </p>
                <p className="text-sm text-quiet">
                  {signName(schedule.sign_id)}. {ACTIONS[schedule.action]}. {describe(schedule)}
                </p>
              </div>
              <div className="flex gap-2">
                {asking === schedule.id ? (
                  <>
                    <Button kind="danger" onClick={() => run(remove(`/schedules/${schedule.id}`))}>
                      Delete {schedule.name}
                    </Button>
                    <Button onClick={() => setAsking(null)}>Keep</Button>
                  </>
                ) : (
                  <>
                    <Button onClick={() => setEditing(schedule)}>Edit</Button>
                    <Button
                      onClick={() => {
                        const { id, ...data } = schedule;
                        void run(put(`/schedules/${id}`, { ...data, enabled: !schedule.enabled }));
                      }}
                    >
                      {schedule.enabled ? "Turn off" : "Turn on"}
                    </Button>
                    <Button onClick={() => setAsking(schedule.id)}>Delete</Button>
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
