import { Link } from "react-router";
import type { Alert, LogEntry, Sign } from "../api/client";
import { useLoad } from "../api/useLoad";
import { LogTable } from "../components/LogTable";
import { Notice, PageTitle, Panel } from "../components/ui";

export function Dashboard() {
  const signs = useLoad<Sign[]>("/signs", 10_000);
  const log = useLoad<LogEntry[]>("/log?limit=8", 10_000);
  const alerts = useLoad<Alert[]>("/alerts", 10_000);
  const error = signs.error ?? log.error ?? alerts.error;

  return (
    <div className="space-y-6">
      <PageTitle title="Dashboard" />
      {error && <Notice tone="bad">{error}</Notice>}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {signs.data?.map((sign) => (
          <Panel key={sign.id} title={sign.name}>
            <p className="text-sm text-quiet">
              {sign.connection_type === "network" ? `${sign.host}:${sign.port}` : "Simulator"}
            </p>
            <p className="mt-2 text-sm">
              {!sign.enabled
                ? "Turned off in the app"
                : sign.retrying
                  ? "Offline. Still trying to send the newest message."
                  : sign.last_seen_at
                    ? `Last reached ${new Date(sign.last_seen_at).toLocaleString()}`
                    : "Not reached yet"}
            </p>
            {sign.enabled && sign.quiet && <p className="mt-2 text-sm">Quiet hours are on, so the sign is dark.</p>}
            {alerts.data
              ?.filter((alert) => alert.sign_id === sign.id && alert.state === "active")
              .slice(0, 1)
              .map((alert) => (
                <p key={alert.id} className="mt-2 text-sm">
                  Showing an alert:{" "}
                  <Link to="/alerts" className="underline">
                    {alert.text}
                  </Link>
                </p>
              ))}
          </Panel>
        ))}
      </div>
      {signs.data?.length === 0 && (
        <Panel title="Add your first sign">
          <p>
            Go to{" "}
            <Link to="/signs" className="underline">
              Signs
            </Link>{" "}
            to add your sign's address and test the connection.
          </p>
        </Panel>
      )}
      {log.data && (
        <Panel title="Recent activity">
          <LogTable entries={log.data} />
        </Panel>
      )}
    </div>
  );
}
