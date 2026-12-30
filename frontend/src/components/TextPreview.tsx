import { useEffect, useState } from "react";
import { type ModuleStyle, type Part, post } from "../api/client";
import { LedPreview } from "../preview/LedPreview";

/** Shows plain text the way a module puts it on the sign. */
export function TextPreview({ text, style }: { text: string; style: ModuleStyle }) {
  const [shown, setShown] = useState<{ parts: Part[]; codes: number[][] }>({ parts: [], codes: [] });
  const { color, font } = style;

  useEffect(() => {
    let current = true;
    const parts: Part[] = [{ type: "text", text, color, font, width: "normal", flash: false }];
    post<{ codes: number[][] }>("/preview", { parts })
      .then(({ codes }) => current && setShown({ parts, codes }))
      // The page already shows an error when the app isn't answering.
      .catch(() => undefined);
    return () => {
      current = false;
    };
  }, [text, color, font]);

  return <LedPreview {...shown} pictures={NONE} mode={style.effect} speed={style.speed} />;
}
const NONE: never[] = [];
