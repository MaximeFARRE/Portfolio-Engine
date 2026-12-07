import { useEffect, useState } from "react";

export type AsyncState<T> = {
  data: T | null;
  status: "idle" | "loading" | "ok" | "error";
  error: string;
};

export function useAsync<T>(
  loader: (signal: AbortSignal) => Promise<T>,
  deps: readonly unknown[],
  options: { enabled?: boolean; debounceMs?: number } = {},
): AsyncState<T> {
  const { enabled = true, debounceMs = 0 } = options;
  const [state, setState] = useState<AsyncState<T>>({
    data: null,
    status: enabled ? "loading" : "idle",
    error: "",
  });

  useEffect(() => {
    if (!enabled) {
      setState({ data: null, status: "idle", error: "" });
      return;
    }
    const controller = new AbortController();
    setState((prev) => ({ ...prev, status: "loading", error: "" }));
    const timer = setTimeout(() => {
      loader(controller.signal)
        .then((data) => {
          if (!controller.signal.aborted) setState({ data, status: "ok", error: "" });
        })
        .catch((err) => {
          if (!controller.signal.aborted) {
            setState((prev) => ({
              data: prev.data,
              status: "error",
              error: err instanceof Error ? err.message : "Erreur inconnue",
            }));
          }
        });
    }, debounceMs);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, enabled]);

  return state;
}
