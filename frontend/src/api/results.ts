import type { SendResult, Sign } from "./client";

export interface NoticeText {
  tone: "good" | "warn" | "bad";
  text: string;
}

export function describeResult(result: SendResult, sign: Sign): NoticeText {
  if (result.result === "confirmed") return { tone: "good", text: `${sign.name} confirmed the message.` };
  if (result.result === "sent_unconfirmed") return { tone: "warn", text: `Sent to ${sign.name}. ${result.error}` };
  if (result.result === "info") return { tone: "warn", text: result.error ?? "" };
  const more = result.retrying ? " The app will keep trying in the background." : "";
  return { tone: "bad", text: `${result.error}${more}` };
}
