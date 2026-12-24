import { useCallback, useEffect, useState } from "react";
import { get } from "./client";

/** Loads from the API, and again every `refreshMs` if given. */
export function useLoad<T>(path: string, refreshMs?: number) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);

  const reload = useCallback(async () => {
    try {
      setData(await get<T>(path));
      setError(null);
    } catch (problem) {
      setError((problem as Error).message);
    }
  }, [path]);

  useEffect(() => {
    void reload();
    if (!refreshMs) return;
    const timer = setInterval(() => void reload(), refreshMs);
    return () => clearInterval(timer);
  }, [reload, refreshMs]);

  return { data, error, reload };
}
