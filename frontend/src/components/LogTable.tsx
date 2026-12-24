import type { LogEntry } from "../api/client";
import { ResultBadge } from "./ui";

export function LogTable({ entries }: { entries: LogEntry[] }) {
  if (!entries.length) return <p className="text-quiet">Nothing has been sent yet.</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-160 text-left text-sm">
        <thead className="text-quiet">
          <tr>
            {["Time", "Sign", "Action", "Result", "Details"].map((heading) => (
              <th key={heading} className="py-2 pr-4 font-medium">
                {heading}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {entries.map((entry) => (
            <tr key={entry.id} className="border-t border-line align-top">
              <td className="py-2 pr-4 whitespace-nowrap">{new Date(entry.created_at).toLocaleString()}</td>
              <td className="py-2 pr-4">{entry.sign_name ?? "App"}</td>
              <td className="py-2 pr-4 first-letter:uppercase">{entry.action}</td>
              <td className="py-2 pr-4">
                <ResultBadge result={entry.result} />
              </td>
              <td className="py-2 break-words">
                {entry.content}
                {entry.error && <div className="text-quiet">{entry.error}</div>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
