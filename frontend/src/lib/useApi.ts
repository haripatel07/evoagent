import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "./api";

interface ApiState<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
}

/**
 * Minimal data hook: one request at a time, explicit loading/error states and
 * a retry function. Deliberately not a state-management library - the dashboard
 * has seven independently-loaded views and nothing more.
 */
export function useApi<T>(loader: () => Promise<T>, deps: unknown[] = []): ApiState<T> & {
  reload: () => void;
} {
  const [state, setState] = useState<ApiState<T>>({ data: null, loading: true, error: null });
  const [nonce, setNonce] = useState(0);
  const alive = useRef(true);

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    setState((previous) => ({ data: previous.data, loading: true, error: null }));
    loader()
      .then((data) => {
        if (!cancelled && alive.current) setState({ data, loading: false, error: null });
      })
      .catch((cause: unknown) => {
        if (cancelled || !alive.current) return;
        const message =
          cause instanceof ApiError ? cause.message : cause instanceof Error ? cause.message : String(cause);
        setState({ data: null, loading: false, error: message });
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, nonce]);

  const reload = useCallback(() => setNonce((value) => value + 1), []);
  return { ...state, reload };
}
