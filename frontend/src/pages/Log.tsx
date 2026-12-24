import { useEffect, useState } from "react";
import { get, type LogEntry } from "../api/client";
import { LogTable } from "../components/LogTable";
import { Button, Notice, PageTitle, Panel } from "../components/ui";

const PAGE = 50;

export function Log() {
  const [entries, setEntries] = useState<LogEntry[]>([]);
  const [more, setMore] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function load(before?: number) {
    try {
      const next = await get<LogEntry[]>(`/log?limit=${PAGE}${before ? `&before=${before}` : ""}`);
      setEntries((current) => (before ? [...current, ...next] : next));
      setMore(next.length === PAGE);
      setError(null);
    } catch (problem) {
      setError((problem as Error).message);
    }
  }
  useEffect(() => void load(), []);

  return (
    <div className="space-y-6">
      <PageTitle title="Update log">
        <Button onClick={() => load()}>Refresh</Button>
      </PageTitle>
      {error && <Notice tone="bad">{error}</Notice>}
      <Panel>
        <LogTable entries={entries} />
        {more && (
          <Button className="mt-4" onClick={() => load(entries.at(-1)?.id)}>
            Show older
          </Button>
        )}
      </Panel>
    </div>
  );
}
