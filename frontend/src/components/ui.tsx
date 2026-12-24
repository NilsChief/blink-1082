import { type ButtonHTMLAttributes, type ReactNode, useId } from "react";
import type { Outcome } from "../api/client";

export function Panel({ title, action, children }: { title?: string; action?: ReactNode; children: ReactNode }) {
  return (
    <section className="rounded-xl border border-line bg-panel p-5">
      {(title || action) && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-semibold">{title}</h2>
          {action}
        </div>
      )}
      {children}
    </section>
  );
}

type Kind = "main" | "plain" | "danger";
const KINDS: Record<Kind, string> = {
  main: "bg-accent text-on-accent hover:brightness-110",
  plain: "border border-line bg-field hover:brightness-110",
  danger: "border border-red-500/60 text-ink hover:bg-red-500/15",
};

export function Button({
  kind = "plain",
  className = "",
  ...rest
}: { kind?: Kind } & ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      type="button"
      className={`rounded-lg px-4 py-2 text-sm font-medium transition disabled:opacity-50 ${KINDS[kind]} ${className}`}
      {...rest}
    />
  );
}

export const fieldStyle =
  "w-full rounded-lg border border-line bg-field px-3 py-2 text-ink placeholder:text-quiet";

export function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: (id: string) => ReactNode;
}) {
  const id = useId();
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-sm font-medium">
        {label}
      </label>
      {children(id)}
      {hint && <p className="mt-1 text-sm text-quiet">{hint}</p>}
    </div>
  );
}

const TONES = {
  good: "border-emerald-500/50 bg-emerald-500/10",
  warn: "border-amber-500/50 bg-amber-500/10",
  bad: "border-red-500/50 bg-red-500/10",
};

export function Notice({ tone, children }: { tone: keyof typeof TONES; children: ReactNode }) {
  return (
    <div role={tone === "bad" ? "alert" : "status"} className={`rounded-lg border px-4 py-3 text-sm ${TONES[tone]}`}>
      {children}
    </div>
  );
}

const RESULTS: Record<Outcome, { label: string; dot: string }> = {
  confirmed: { label: "Confirmed", dot: "bg-emerald-500" },
  sent_unconfirmed: { label: "Sent, unconfirmed", dot: "bg-amber-500" },
  failed: { label: "Failed", dot: "bg-red-500" },
  info: { label: "Info", dot: "bg-sky-500" },
};

export function ResultBadge({ result }: { result: Outcome }) {
  const { label, dot } = RESULTS[result];
  return (
    <span className="inline-flex items-center gap-2 whitespace-nowrap">
      <span className={`size-2 rounded-full ${dot}`} />
      {label}
    </span>
  );
}

export function PageTitle({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h1 className="text-2xl font-semibold">{title}</h1>
      {children}
    </div>
  );
}
