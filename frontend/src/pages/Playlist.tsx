import { useState } from "react";
import { Link } from "react-router";
import { type Message, type Module, type Playlist, type PlaylistEntry, put, type Sign } from "../api/client";
import type { NoticeText } from "../api/results";
import { useLoad } from "../api/useLoad";
import { Button, Field, fieldStyle, Notice, PageTitle, Panel } from "../components/ui";

const MAX_ITEMS = 20;

function Editor({ sign, messages, modules }: { sign: Sign; messages: Message[]; modules: Module[] }) {
  const path = `/signs/${sign.id}/playlist`;
  const { data, error, reload } = useLoad<Playlist>(path, 5_000);
  // Null until the person changes something, so that refreshing can't undo their edits.
  const [edited, setEdited] = useState<PlaylistEntry[] | null>(null);
  const [adding, setAdding] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<NoticeText | null>(null);
  const items = edited ?? data?.items ?? [];

  const lists = { message: messages, module: modules };
  const describe = ({ kind, id }: PlaylistEntry) => {
    const found = lists[kind].find((item) => item.id === id);
    if (kind === "message") return { name: found?.name ?? "Deleted message", note: "Message" };
    const module = found as Module | undefined;
    if (!module) return { name: "Deleted module", note: "Module" };
    const empty = module.enabled ? "Module, has nothing to show now" : "Module, turned off";
    return { name: module.name, note: module.text ? `Module: ${module.text}` : empty };
  };

  async function save(active: boolean) {
    setBusy(true);
    setNotice(null);
    try {
      await put(path, { items, active });
      setEdited(null);
      setNotice(active ? null : { tone: "good", text: `Saved. The app no longer updates ${sign.name}.` });
      await reload();
    } catch (problem) {
      setNotice({ tone: "bad", text: (problem as Error).message });
    }
    setBusy(false);
  }

  const first = messages.length ? `message:${messages[0].id}` : modules.length ? `module:${modules[0].id}` : "";
  const choice = adding || first;
  function add() {
    const [kind, id] = choice.split(":");
    setEdited([...items, { kind: kind as PlaylistEntry["kind"], id: Number(id) }]);
  }

  return (
    <Panel title={sign.name}>
      <div className="space-y-4">
        {error && <Notice tone="bad">{error}</Notice>}
        {data?.active && (
          <Notice tone={data.problem ? "bad" : data.loaded ? "good" : "warn"}>
            {data.problem
              ? `${data.problem} The app keeps trying.`
              : data.loaded
                ? "Playing. The app updates the sign when something changes."
                : "Sending the playlist to the sign..."}
          </Notice>
        )}
        {!sign.memory_managed && (
          <Notice tone="warn">
            A playlist needs the sign's memory. Choose Set up memory on the{" "}
            <Link to="/signs" className="underline">
              Signs
            </Link>{" "}
            page first. It erases everything stored on the sign.
          </Notice>
        )}
        {items.length === 0 && <p className="text-quiet">Nothing in the playlist yet.</p>}
        <ol className="divide-y divide-line">
          {items.map((item, index) => {
            const { name, note } = describe(item);
            const move = (step: number) => setEdited(items.toSpliced(index, 1).toSpliced(index + step, 0, item));
            return (
              <li key={index} className="flex flex-wrap items-center gap-3 py-3">
                <span className="w-6 text-quiet">{index + 1}</span>
                <div className="min-w-0 flex-1">
                  <p className="font-medium">{name}</p>
                  <p className="truncate text-sm text-quiet">{note}</p>
                </div>
                <div className="flex gap-2">
                  <Button disabled={index === 0} aria-label={`Move ${name} up`} onClick={() => move(-1)}>
                    Up
                  </Button>
                  <Button
                    disabled={index === items.length - 1}
                    aria-label={`Move ${name} down`}
                    onClick={() => move(1)}
                  >
                    Down
                  </Button>
                  <Button aria-label={`Remove ${name}`} onClick={() => setEdited(items.toSpliced(index, 1))}>
                    Remove
                  </Button>
                </div>
              </li>
            );
          })}
        </ol>
        {first ? (
          <div className="flex items-end gap-2">
            <div className="max-w-md flex-1">
              <Field label="Add to the playlist">
                {(id) => (
                  <select id={id} className={fieldStyle} value={choice} onChange={(e) => setAdding(e.target.value)}>
                    <optgroup label="Modules">
                      {modules.map((module) => (
                        <option key={module.id} value={`module:${module.id}`}>
                          {module.name}
                          {module.enabled ? "" : " (turned off)"}
                        </option>
                      ))}
                    </optgroup>
                    <optgroup label="Messages">
                      {messages.map((message) => (
                        <option key={message.id} value={`message:${message.id}`}>
                          {message.name}
                        </option>
                      ))}
                    </optgroup>
                  </select>
                )}
              </Field>
            </div>
            <Button disabled={items.length >= MAX_ITEMS} onClick={add}>
              Add
            </Button>
          </div>
        ) : (
          <p>Create a message or a module first.</p>
        )}
        <div className="flex flex-wrap gap-2">
          <Button
            kind="main"
            disabled={busy || !items.length || !sign.memory_managed || !sign.enabled}
            onClick={() => save(true)}
          >
            {data?.active ? "Save and restart" : "Save and start"}
          </Button>
          {data?.active ? (
            <Button disabled={busy} onClick={() => save(false)}>
              Stop updating
            </Button>
          ) : (
            <Button disabled={busy || !edited} onClick={() => save(false)}>
              Save only
            </Button>
          )}
        </div>
        {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}
      </div>
    </Panel>
  );
}

export function PlaylistPage() {
  const signs = useLoad<Sign[]>("/signs");
  const messages = useLoad<Message[]>("/messages");
  const modules = useLoad<Module[]>("/modules", 10_000);
  const [signId, setSignId] = useState<number | null>(null);
  const sign = signs.data?.find((item) => item.id === signId) ?? signs.data?.[0];
  const error = signs.error ?? messages.error ?? modules.error;

  return (
    <div className="space-y-6">
      <PageTitle title="Playlist">
        {(signs.data?.length ?? 0) > 1 && (
          <select
            aria-label="Sign"
            className={`${fieldStyle} max-w-60`}
            value={sign?.id}
            onChange={(e) => setSignId(Number(e.target.value))}
          >
            {signs.data?.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
        )}
      </PageTitle>
      <p className="text-quiet">
        The sign shows these one after the other. Modules with nothing to show are skipped. Sending a single message stops
        the playlist.
      </p>
      {error && <Notice tone="bad">{error}</Notice>}
      {signs.data?.length === 0 && <p>Add a sign first.</p>}
      {sign && messages.data && modules.data && (
        <Editor key={sign.id} sign={sign} messages={messages.data} modules={modules.data} />
      )}
    </div>
  );
}
