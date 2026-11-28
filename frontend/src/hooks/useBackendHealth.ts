import { useCallback, useEffect, useState } from "react";
import { fetchBackendHealth } from "../services/healthApi";
import type { ConnectionState, HealthStatusResponse } from "../types/health";

export interface UseBackendHealthResult {
  state: ConnectionState;
  data: HealthStatusResponse | null;
  error: string | null;
  latencyMs: number | null;
  lastCheckedAt: Date | null;
  refresh: () => Promise<boolean>;
}

export function useBackendHealth(pollIntervalMs = 30000): UseBackendHealthResult {
  const [state, setState] = useState<ConnectionState>("checking");
  const [data, setData] = useState<HealthStatusResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [latencyMs, setLatencyMs] = useState<number | null>(null);
  const [lastCheckedAt, setLastCheckedAt] = useState<Date | null>(null);

  const checkHealth = useCallback(async (signal?: AbortSignal): Promise<boolean> => {
    const startedAt = performance.now();
    try {
      const payload = await fetchBackendHealth(signal);
      setLatencyMs(Math.round(performance.now() - startedAt));
      setData(payload);
      setError(null);
      setState("connected");
      setLastCheckedAt(new Date());
      return true;
    } catch (err) {
      if (signal?.aborted) {
        return false;
      }
      setLatencyMs(null);
      setData(null);
      setState("disconnected");
      setError(
        err instanceof Error
          ? err.message
          : "Unable to reach the backend API.",
      );
      setLastCheckedAt(new Date());
      return false;
    }
  }, []);

  const refresh = useCallback(async (): Promise<boolean> => {
    setState("checking");
    return checkHealth();
  }, [checkHealth]);

  useEffect(() => {
    const controller = new AbortController();
    void checkHealth(controller.signal);

    const timer = window.setInterval(() => {
      void checkHealth();
    }, pollIntervalMs);

    return () => {
      controller.abort();
      window.clearInterval(timer);
    };
  }, [checkHealth, pollIntervalMs]);

  return {
    state,
    data,
    error,
    latencyMs,
    lastCheckedAt,
    refresh,
  };
}
