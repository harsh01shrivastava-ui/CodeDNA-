import { useCallback, useEffect, useRef, useState } from "react";
import { fetchHealth } from "../services/analysisApi.ts";
import type { HealthResponse } from "../types/api.ts";

export type BackendHealthStatus = "checking" | "online" | "offline";

export interface BackendHealthState {
  status: BackendHealthStatus;
  health: HealthResponse | null;
  error: string | null;
  recheck: () => void;
}

/**
 * Checks `GET /health` when the app loads and exposes a manual recheck trigger.
 */
export function useBackendHealth(): BackendHealthState {
  const [status, setStatus] = useState<BackendHealthStatus>("checking");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const check = useCallback(() => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setStatus("checking");
    setError(null);

    fetchHealth(controller.signal)
      .then((data) => {
        if (controller.signal.aborted) return;
        setHealth(data);
        setStatus("online");
      })
      .catch((err) => {
        if (controller.signal.aborted) return;
        setHealth(null);
        setStatus("offline");
        setError(err instanceof Error ? err.message : "Backend is unreachable.");
      });
  }, []);

  useEffect(() => {
    check();
    return () => {
      abortRef.current?.abort();
    };
  }, [check]);

  return { status, health, error, recheck: check };
}
