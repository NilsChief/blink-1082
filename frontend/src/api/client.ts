export interface Sign {
  id: number;
  name: string;
  model: string;
  connection_type: "network" | "simulator";
  host: string | null;
  port: number | null;
  enabled: boolean;
  memory_managed: boolean;
  last_seen_at: string | null;
  retrying: boolean;
  /** Quiet hours are on now. */
  quiet: boolean;
}
export type SignInput = Pick<Sign, "name" | "connection_type" | "host" | "port" | "enabled">;

export interface Picture {
  id: number;
  name: string;
  width: number;
  height: number;
  /** One digit per dot, row by row. 0 is off, 1 to 8 are the sign's colors. */
  pixels: string;
}

export interface TextPart {
  type: "text";
  text: string;
  color: string;
  font: string;
  width: string;
  flash: boolean;
}
export interface PicturePart {
  type: "picture";
  image_id: number;
}
export type Part = TextPart | PicturePart;

export interface MessageInput {
  name: string;
  parts: Part[];
  display_mode: string;
  speed: number;
  sound: string | null;
}
export interface Message extends MessageInput {
  id: number;
  updated_at: string;
}

export type Outcome = "confirmed" | "sent_unconfirmed" | "failed" | "info";
export interface SendResult {
  result: Outcome;
  error: string | null;
  retrying: boolean;
}
export interface TestResult extends SendResult {
  info: {
    firmware: string;
    firmware_date: string;
    sign_time: string;
    memory_total: number;
    memory_free: number;
  } | null;
}

export interface TestCard {
  key: string;
  title: string;
  look_for: string;
  needs_memory: boolean;
}

export interface ModuleSetting {
  key: string;
  label: string;
  type: "text" | "url" | "number" | "choice" | "yes_no" | "secret";
  hint: string | null;
  required: boolean;
  default: string | number | boolean | null;
  options: Record<string, string>;
  min: number | null;
  max: number | null;
}
export interface ModuleStyle {
  color: string;
  font: string;
  effect: string;
  speed: number;
}
/** A kind of module, from its module.json file. */
export interface ModuleType {
  key: string;
  name: string;
  description: string;
  /** Waits for text from another program instead of fetching it. */
  push: boolean;
  default_interval_seconds: number;
  min_interval_seconds: number;
  settings: ModuleSetting[];
  style: ModuleStyle;
}
export interface ModuleInput {
  module_key: string;
  name: string;
  enabled: boolean;
  interval_seconds: number;
  values: Record<string, string | number | boolean | null>;
  style: ModuleStyle;
}
export interface Module extends ModuleInput {
  id: number;
  last_run_at: string | null;
  last_status: "never" | "ok" | "error";
  last_error: string | null;
  text: string;
  saved_secrets: string[];
}

export interface PlaylistEntry {
  kind: "message" | "module";
  id: number;
}
export interface Playlist {
  id: number;
  name: string;
  items: PlaylistEntry[];
  active: boolean;
  loaded: boolean;
  problem: string | null;
}

export interface AlertInput {
  text: string;
  /** Null means every sign. */
  sign_id: number | null;
  color: string;
  display_mode: string;
  minutes: number;
  beep: boolean;
}
export interface Alert {
  id: number;
  sign_id: number;
  text: string;
  color: string;
  display_mode: string;
  source: string;
  created_at: string;
  expires_at: string;
  state: "active" | "ended";
}

export type ScheduleAction = "activate_playlist" | "quiet_hours" | "clock_sync";
export interface ScheduleInput {
  sign_id: number;
  name: string;
  action: ScheduleAction;
  playlist_id: number | null;
  days: string[];
  start_time: string;
  end_time: string | null;
  enabled: boolean;
}
export interface Schedule extends ScheduleInput {
  id: number;
}

export interface LogEntry {
  id: number;
  created_at: string;
  sign_name: string | null;
  source: string;
  action: string;
  content: string | null;
  result: Outcome;
  error: string | null;
  duration_ms: number | null;
}

export interface Appearance {
  app_name: string;
  theme: "dark" | "light";
  accent_color: string;
  background_color: string;
  log_retention_days: number;
}

export interface DatabaseLocation {
  host: string;
  port: number;
  name: string;
  user: string;
}
export interface DatabaseState extends DatabaseLocation {
  has_password: boolean;
  problem: string | null;
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new Error("The app isn't answering. Check that the container is running.");
  }
  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new Error(problemText(data));
  return data as T;
}

function problemText(data: unknown): string {
  const detail = (data as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item: { msg: string; loc: (string | number)[] }) => {
        const field = item.loc.slice(1).filter((step) => typeof step === "string").join(" ").replaceAll("_", " ");
        const text = item.msg.replace(/^Value error, /, "");
        return field ? `${field}: ${text}` : text;
      })
      .join(" ");
  }
  return "Something went wrong. The log file has the details.";
}

export const get = <T>(path: string) => call<T>("GET", path);
export const post = <T>(path: string, body: unknown = {}) => call<T>("POST", path, body);
export const put = <T>(path: string, body: unknown) => call<T>("PUT", path, body);
export const remove = (path: string) => call<void>("DELETE", path);
