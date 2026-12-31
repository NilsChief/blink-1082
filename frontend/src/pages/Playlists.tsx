import { useState } from "react";
import { Link } from "react-router";
import { type Message, type Module, type Playlist, type PlaylistEntry, post, put, remove, type Sign } from "../api/client";
import type { NoticeText } from "../api/results";
import { useLoad } from "../api/useLoad";
import { Button, Field, fieldStyle, Notice, PageTitle, Panel } from "../components/ui";

const MAX_ITEMS = 20;

interface Props {
  sign: Sign;
  /** Null for a new playlist. */
  playlist: Playlist | null;
  messages: Message[];
  modules: Module[];
  onChanged: () => Promise<void>;
  onSaved: (id: number) => void;
  onDeleted: () => void;
  /** Kept by the page, because saving a new playlist opens a new editor. */
  notice: NoticeText | null;
  setNotice: (notice: NoticeText | null) => void;
}

function Editor(props: Props) {
  const { sign, playlist, messages, modules, onChanged, onSaved, onDeleted, notice, setNotice } = props;
  // Null until the person changes something, so that refreshing can't undo their edits.
  const [edited, setEdited] = useState<PlaylistEntry[] | null>(null);
  const [name, setName] = useState(playlist?.name ?? "");
  const [asking, setAsking] = useState(false);
  const [adding, setAdding] = useState("");
  const [busy, setBusy] = useState(false);
  const items = edited ?? playlist?.items ?? [];

  const lists = { message: messages, module: modules };
  const describe = ({ kind, id }: PlaylistEntry) => {
    const found = lists[kind].find((item) => item.id === id);
    if (kind === "message") return { name: found?.name ?? "Deleted message", note: "Message" };
    const module = found as Module | undefined;
    if (!module) return { name: "Deleted module", note: "Module" };
    const empty = module.enabled ? "Module, has nothing to show now" : "Module, turned off";
    return { name: module.name, note: module.text ? `Module: ${module.text}` : empty };
  };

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

  const save = (start: boolean) =>
    run(async () => {
      const input = { name, items };
      const saved = await (playlist
        ? put<Playlist>(`/playlists/${playlist.id}`, input)
        : post<Playlist>(`/signs/${sign.id}/playlists`, input));
      setEdited(null);
      try {
        if (start) await post(`/playlists/${saved.id}/start`);
        else setNotice({ tone: "good", text: "Saved." });
      } finally {
        await onChanged();
        onSaved(saved.id);
      }
    });

  const stop = () =>
    run(async () => {
      await post(`/playlists/${playlist?.id}/stop`);
      setNotice({ tone: "good", text: `Stopped. ${sign.name} keeps showing the last content.` });
      await onChanged();
    });

  const erase = () =>
    run(async () => {
      await remove(`/playlists/${playlist?.id}`);
      onDeleted();
      await onChanged();
    });

  const first = messages.length ? `message:${messages[0].id}` : modules.length ? `module:${modules[0].id}` : "";
  const choice = adding || first;
  function add() {
    const [kind, id] = choice.split(":");
    setEdited([...items, { kind: kind as PlaylistEntry["kind"], id: Number(id) }]);
  }

  return (
    <Panel title={playlist ? `Edit ${playlist.name}` : "New playlist"}>
      <div className="space-y-4">
        {playlist?.active && (
          <Notice tone={playlist.problem ? "bad" : playlist.loaded ? "good" : "warn"}>
            {playlist.problem
              ? `${playlist.problem} The app keeps trying.`
              : playlist.loaded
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
        <div className="max-w-md">
          <Field label="Name">
            {(id) => (
              <input
                id={id}
                maxLength={100}
                className={fieldStyle}
                value={name}
                placeholder="Workday"
                onChange={(e) => setName(e.target.value)}
              />
            )}
          </Field>
        </div>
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
            disabled={busy || !name.trim() || !items.length || !sign.memory_managed || !sign.enabled}
            onClick={() => save(true)}
          >
            {playlist?.active ? "Save and restart" : "Save and start"}
          </Button>
          <Button disabled={busy || !name.trim()} onClick={() => save(false)}>
            Save only
          </Button>
          {playlist?.active && (
            <Button disabled={busy} onClick={stop}>
              Stop
            </Button>
          )}
          {playlist && !asking && (
            <Button kind="danger" disabled={busy} onClick={() => setAsking(true)}>
              Delete
            </Button>
          )}
        </div>
        {asking && (
          <Notice tone="warn">
            <p>Delete {playlist?.name}? Schedules that start it are deleted too.</p>
            <div className="mt-3 flex gap-2">
              <Button kind="danger" onClick={erase}>
                Delete playlist
              </Button>
              <Button onClick={() => setAsking(false)}>Cancel</Button>
            </div>
          </Notice>
        )}
        {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}
      </div>
    </Panel>
  );
}

function SignPlaylists({ sign, messages, modules }: Pick<Props, "sign" | "messages" | "modules">) {
  const { data, error, reload } = useLoad<Playlist[]>(`/signs/${sign.id}/playlists`, 5_000);
  const [chosen, setChosen] = useState<number | "new" | null>(null);
  const [notice, setNotice] = useState<NoticeText | null>(null);
  if (!data) return error && <Notice tone="bad">{error}</Notice>;
  function choose(playlist: number | "new") {
    setChosen(playlist);
    setNotice(null);
  }
  const open =
    chosen === "new"
      ? null
      : (data.find((playlist) => playlist.id === chosen) ?? data.find((playlist) => playlist.active) ?? data[0] ?? null);

  return (
    <div className="space-y-6">
      {error && <Notice tone="bad">{error}</Notice>}
      <div className="flex flex-wrap gap-2">
        {data.map((playlist) => (
          <Button
            key={playlist.id}
            kind={playlist.id === open?.id ? "main" : "plain"}
            aria-pressed={playlist.id === open?.id}
            onClick={() => choose(playlist.id)}
          >
            {playlist.name}
            {playlist.active ? " (playing)" : ""}
          </Button>
        ))}
        {data.length > 0 && (
          <Button kind={open ? "plain" : "main"} aria-pressed={!open} onClick={() => choose("new")}>
            New playlist
          </Button>
        )}
      </div>
      <Editor
        key={open?.id ?? "new"}
        sign={sign}
        playlist={open}
        messages={messages}
        modules={modules}
        onChanged={reload}
        onSaved={setChosen}
        onDeleted={() => setChosen(null)}
        notice={notice}
        setNotice={setNotice}
      />
    </div>
  );
}

export function Playlists() {
  const signs = useLoad<Sign[]>("/signs");
  const messages = useLoad<Message[]>("/messages");
  const modules = useLoad<Module[]>("/modules", 10_000);
  const [signId, setSignId] = useState<number | null>(null);
  const sign = signs.data?.find((item) => item.id === signId) ?? signs.data?.[0];
  const error = signs.error ?? messages.error ?? modules.error;

  return (
    <div className="space-y-6">
      <PageTitle title="Playlists">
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
        A playlist shows its items one after the other and skips modules with nothing to show. Each sign plays one at a
        time. Sending a single message stops it. To start playlists by the clock, use{" "}
        <Link to="/schedules" className="underline">
          Schedules
        </Link>
        .
      </p>
      {error && <Notice tone="bad">{error}</Notice>}
      {signs.data?.length === 0 && <p>Add a sign first.</p>}
      {sign && messages.data && modules.data && (
        <SignPlaylists key={sign.id} sign={sign} messages={messages.data} modules={modules.data} />
      )}
    </div>
  );
}
