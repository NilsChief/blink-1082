import { type FormEvent, useState } from "react";
import { Link } from "react-router";
import {
  type Module,
  type ModuleInput,
  type ModuleSetting,
  type ModuleType,
  post,
  put,
  remove,
} from "../api/client";
import type { NoticeText } from "../api/results";
import { useLoad } from "../api/useLoad";
import { EffectChoice, SpeedChoice } from "../components/EffectChoice";
import { Choice, COLORS, FONTS } from "../components/PartEditor";
import { TextPreview } from "../components/TextPreview";
import { Button, Field, fieldStyle, Notice, PageTitle, Panel } from "../components/ui";

type Value = string | number | boolean | null;

function SettingField({
  setting,
  value,
  saved,
  onChange,
}: {
  setting: ModuleSetting;
  value: Value;
  saved: boolean;
  onChange: (value: Value) => void;
}) {
  if (setting.type === "yes_no")
    return (
      <label className="flex items-center gap-2 self-end pb-2.5 text-sm">
        <input type="checkbox" checked={Boolean(value)} onChange={(e) => onChange(e.target.checked)} />
        {setting.label}
      </label>
    );
  if (setting.type === "choice")
    return <Choice label={setting.label} options={setting.options} value={String(value ?? "")} onChange={onChange} />;
  const types = { text: "text", url: "url", number: "number", secret: "password" };
  return (
    <Field label={setting.label} hint={setting.hint ?? undefined}>
      {(id) => (
        <input
          id={id}
          type={types[setting.type as keyof typeof types]}
          step="any"
          min={setting.min ?? undefined}
          max={setting.max ?? undefined}
          required={setting.required}
          autoComplete="new-password"
          className={fieldStyle}
          value={String(value ?? "")}
          placeholder={saved ? "Saved. Leave empty to keep it" : ""}
          onChange={(e) => onChange(setting.type === "number" && e.target.value ? Number(e.target.value) : e.target.value)}
        />
      )}
    </Field>
  );
}

function ModuleForm({
  type,
  module,
  onDone,
}: {
  type: ModuleType;
  module: Module | null;
  onDone: (saved: boolean) => void;
}) {
  const [form, setForm] = useState<ModuleInput>(
    module ?? {
      module_key: type.key,
      name: type.name,
      enabled: true,
      interval_seconds: type.default_interval_seconds,
      values: Object.fromEntries(type.settings.map((setting) => [setting.key, setting.default])),
      style: type.style,
    },
  );
  const [error, setError] = useState<string | null>(null);
  const change = (part: Partial<ModuleInput>) => setForm({ ...form, ...part });
  const style = (part: Partial<ModuleInput["style"]>) => change({ style: { ...form.style, ...part } });

  async function save(event: FormEvent) {
    event.preventDefault();
    try {
      await (module ? put(`/modules/${module.id}`, form) : post("/modules", form));
      onDone(true);
    } catch (problem) {
      setError((problem as Error).message);
    }
  }

  return (
    <Panel title={module ? `Edit ${module.name}` : `Add ${type.name}`}>
      <form onSubmit={save} className="space-y-4">
        <p className="text-sm text-quiet">{type.description}</p>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Name">
            {(id) => (
              <input
                id={id}
                required
                maxLength={100}
                className={fieldStyle}
                value={form.name}
                onChange={(e) => change({ name: e.target.value })}
              />
            )}
          </Field>
          {type.settings.map((setting) => (
            <SettingField
              key={setting.key}
              setting={setting}
              value={form.values[setting.key] ?? null}
              saved={module?.saved_secrets.includes(setting.key) ?? false}
              onChange={(value) => change({ values: { ...form.values, [setting.key]: value } })}
            />
          ))}
          {!type.push && (
            <Field label="Update every (seconds)" hint={`At least ${type.min_interval_seconds}.`}>
              {(id) => (
                <input
                  id={id}
                  type="number"
                  min={type.min_interval_seconds}
                  max={86400}
                  required
                  className={fieldStyle}
                  value={form.interval_seconds || ""}
                  onChange={(e) => change({ interval_seconds: Number(e.target.value) })}
                />
              )}
            </Field>
          )}
        </div>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Choice label="Color" options={COLORS} value={form.style.color} onChange={(color) => style({ color })} />
          <Choice label="Font" options={FONTS} value={form.style.font} onChange={(font) => style({ font })} />
          <EffectChoice value={form.style.effect} onChange={(effect) => style({ effect })} />
          <SpeedChoice value={form.style.speed} onChange={(speed) => style({ speed })} />
        </div>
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

function WebhookHelp({ id }: { id: number }) {
  const address = `${location.origin}/api/webhook/${id}`;
  return (
    <details className="mt-3 text-sm">
      <summary className="cursor-pointer text-quiet">How to send text here from Home Assistant</summary>
      <p className="mt-2">Add this to configuration.yaml and restart Home Assistant:</p>
      <pre className="mt-2 overflow-x-auto rounded-lg bg-field p-3">{`rest_command:
  led_sign:
    url: "${address}"
    method: POST
    content_type: "application/json; charset=utf-8"
    payload: '{"text": {{ text | to_json }}, "minutes": {{ minutes | default(10) }}}'`}</pre>
      <p className="mt-2">Then use this action in an automation. Empty text hides the module again.</p>
      <pre className="mt-2 overflow-x-auto rounded-lg bg-field p-3">{`action: rest_command.led_sign
data:
  text: "Garage door is open"
  minutes: 15`}</pre>
    </details>
  );
}

function ModuleCard({
  module,
  type,
  onEdit,
  onChanged,
}: {
  module: Module;
  type: ModuleType | undefined;
  onEdit: () => void;
  onChanged: () => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState(false);
  const [notice, setNotice] = useState<NoticeText | null>(null);

  async function run(work: () => Promise<NoticeText | null>) {
    setBusy(true);
    setNotice(null);
    try {
      setNotice(await work());
      await onChanged();
    } catch (problem) {
      setNotice({ tone: "bad", text: (problem as Error).message });
    }
    setBusy(false);
  }

  const status = module.last_run_at
    ? `Last update ${new Date(module.last_run_at).toLocaleString()}`
    : type?.push
      ? "No text received yet"
      : "Not updated yet";

  return (
    <Panel
      title={module.name}
      action={
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={module.enabled}
            disabled={busy || !type}
            onChange={(e) =>
              run(async () => {
                await put(`/modules/${module.id}`, { ...module, enabled: e.target.checked });
                return null;
              })
            }
          />
          On
        </label>
      }
    >
      {module.enabled && module.text && <TextPreview text={module.text} style={module.style} />}
      <p className="mt-3 text-sm break-words">{module.enabled ? module.text : "Turned off"}</p>
      <p className="mt-1 text-sm text-quiet">{status}</p>
      {module.last_error && (
        <div className="mt-3">
          <Notice tone="bad">{module.last_error}</Notice>
        </div>
      )}
      {type?.push && <WebhookHelp id={module.id} />}
      <div className="mt-4 flex flex-wrap gap-2">
        {asking ? (
          <>
            <Button
              kind="danger"
              onClick={() =>
                run(async () => {
                  await remove(`/modules/${module.id}`);
                  return null;
                })
              }
            >
              Delete {module.name}
            </Button>
            <Button onClick={() => setAsking(false)}>Keep</Button>
          </>
        ) : (
          <>
            {type && !type.push && (
              <Button
                disabled={busy}
                onClick={() =>
                  run(async () => {
                    const { problem } = await post<{ problem: string | null }>(`/modules/${module.id}/run`);
                    // A problem shows up in the module's own error box.
                    return problem ? null : { tone: "good", text: "Updated." };
                  })
                }
              >
                {busy ? "Working..." : "Update now"}
              </Button>
            )}
            <Button disabled={!type} onClick={onEdit}>
              Edit
            </Button>
            <Button onClick={() => setAsking(true)}>Delete</Button>
          </>
        )}
      </div>
      {notice && (
        <div className="mt-3">
          <Notice tone={notice.tone}>{notice.text}</Notice>
        </div>
      )}
    </Panel>
  );
}

export function Modules() {
  const modules = useLoad<Module[]>("/modules", 10_000);
  const types = useLoad<{ types: ModuleType[]; problems: string[] }>("/module-types");
  const [editing, setEditing] = useState<{ type: ModuleType; module: Module | null } | null>(null);
  const typeOf = (key: string) => types.data?.types.find((type) => type.key === key);
  const error = modules.error ?? types.error;

  return (
    <div className="space-y-6">
      <PageTitle title="Modules" />
      <p className="text-quiet">
        Modules fetch live information. Turn one on here, then add it to a sign's{" "}
        <Link to="/playlists" className="underline">
          playlist
        </Link>
        .
      </p>
      {error && <Notice tone="bad">{error}</Notice>}
      {types.data?.problems.map((problem) => (
        <Notice key={problem} tone="warn">
          {problem}
        </Notice>
      ))}
      {editing && (
        <ModuleForm
          key={`${editing.type.key}${editing.module?.id ?? ""}`}
          {...editing}
          onDone={(saved) => {
            setEditing(null);
            if (saved) void modules.reload();
          }}
        />
      )}
      <div className="grid gap-4 xl:grid-cols-2">
        {modules.data?.map((module) => (
          <ModuleCard
            key={module.id}
            module={module}
            type={typeOf(module.module_key)}
            onEdit={() => {
              const type = typeOf(module.module_key);
              if (type) setEditing({ type, module });
              scrollTo({ top: 0 });
            }}
            onChanged={modules.reload}
          />
        ))}
      </div>
      <Panel title="Add a module" action={<Button onClick={() => types.reload()}>Look for new modules</Button>}>
        <ul className="divide-y divide-line">
          {types.data?.types.map((type) => (
            <li key={type.key} className="flex items-center justify-between gap-4 py-3">
              <div>
                <p className="font-medium">{type.name}</p>
                <p className="text-sm text-quiet">{type.description}</p>
              </div>
              <Button
                aria-label={`Add ${type.name}`}
                onClick={() => {
                  setEditing({ type, module: null });
                  scrollTo({ top: 0 });
                }}
              >
                Add
              </Button>
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  );
}
