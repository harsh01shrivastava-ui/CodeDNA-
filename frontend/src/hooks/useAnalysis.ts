import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ApiError } from "../services/apiClient.ts";
import {
  fetchJobResult,
  fetchJobStatus,
  listAnalysisJobs,
  runSyncAnalysis,
  submitAnalysisJob,
} from "../services/analysisApi.ts";
import type {
  AnalysisMode,
  AnalysisRequest,
  ErrorDetail,
  FullAnalysisResponse,
  JobStatusResponse,
} from "../types/api.ts";

const DEFAULT_POLL_INTERVAL_MS = 600;

export interface PartialIssue {
  module: "scan" | "complexity" | "dependencies" | "evolution" | "debt";
  message: string;
}

export interface UseAnalysisReturn {
  mode: AnalysisMode;
  setMode: (mode: AnalysisMode) => void;
  isLoading: boolean;
  activeJob: JobStatusResponse | null;
  recentJobs: JobStatusResponse[];
  result: FullAnalysisResponse | null;
  error: ErrorDetail | null;
  partialIssues: PartialIssue[];
  runAnalysis: (request: AnalysisRequest) => Promise<void>;
  loadJobResult: (jobId: string) => Promise<void>;
  refreshRecentJobs: () => Promise<void>;
  cancel: () => void;
  clearError: () => void;
}

function toErrorDetail(err: unknown): ErrorDetail {
  if (err instanceof ApiError) {
    return {
      code: err.code,
      message: err.message,
      details: err.details,
    };
  }
  return {
    code: "CLIENT_ERROR",
    message: err instanceof Error ? err.message : "An unexpected error occurred.",
    details: null,
  };
}

function collectPartialIssues(result: FullAnalysisResponse): PartialIssue[] {
  const issues: PartialIssue[] = [];

  if (result.scan && result.scan.errors.length > 0) {
    issues.push({
      module: "scan",
      message: `${result.scan.errors.length} path(s) could not be read during scanning.`,
    });
  }
  if (result.complexity && result.complexity.error_files > 0) {
    issues.push({
      module: "complexity",
      message: `${result.complexity.error_files} Python file(s) had syntax or read errors during complexity analysis.`,
    });
  }
  if (result.dependencies && result.dependencies.error_files > 0) {
    issues.push({
      module: "dependencies",
      message: `${result.dependencies.error_files} Python file(s) could not be parsed for dependencies.`,
    });
  }
  if (result.evolution && result.evolution.status !== "ok") {
    issues.push({
      module: "evolution",
      message:
        result.evolution.error?.message ??
        `Git evolution status: ${result.evolution.status}.`,
    });
  }
  if (result.debt && result.debt.error_files > 0) {
    issues.push({
      module: "debt",
      message: `${result.debt.error_files} file(s) had errors during technical debt analysis.`,
    });
  }

  return issues;
}

export interface UseAnalysisOptions {
  pollIntervalMs?: number;
  backgroundJobsEnabled?: boolean;
}

/**
 * Manages repository analysis lifecycle for both background job polling
 * (default locally) and synchronous execution (default on serverless runtimes),
 * with full cancellation and error handling.
 */
export function useAnalysis(
  options: UseAnalysisOptions = {},
): UseAnalysisReturn {
  const {
    pollIntervalMs = DEFAULT_POLL_INTERVAL_MS,
    backgroundJobsEnabled = true,
  } = options;

  // Default to background jobs locally once /health confirms support;
  // stay in sync mode until confirmed or when disabled on serverless runtimes.
  const [modePreference, setModePreference] = useState<AnalysisMode | null>(null);
  const effectiveMode: AnalysisMode = backgroundJobsEnabled
    ? (modePreference ?? "job")
    : "sync";

  const setMode = useCallback(
    (nextMode: AnalysisMode) => {
      if (!backgroundJobsEnabled && nextMode === "job") {
        setModePreference("sync");
        return;
      }
      setModePreference(nextMode);
    },
    [backgroundJobsEnabled],
  );

  const [isLoading, setIsLoading] = useState(false);
  const [activeJob, setActiveJob] = useState<JobStatusResponse | null>(null);
  const [recentJobs, setRecentJobs] = useState<JobStatusResponse[]>([]);
  const [result, setResult] = useState<FullAnalysisResponse | null>(null);
  const [error, setError] = useState<ErrorDetail | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const pollTimerRef = useRef<number | null>(null);

  const stopPendingWork = useCallback(() => {
    if (pollTimerRef.current !== null) {
      window.clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }
    abortRef.current?.abort();
    abortRef.current = null;
  }, []);

  const refreshRecentJobs = useCallback(async () => {
    if (!backgroundJobsEnabled) {
      setRecentJobs([]);
      return;
    }
    try {
      const jobs = await listAnalysisJobs(10);
      setRecentJobs(jobs);
    } catch {
      // Non-critical sidebar list; ignore background refresh failures silently.
    }
  }, [backgroundJobsEnabled]);

  useEffect(() => {
    void refreshRecentJobs();
    return () => {
      stopPendingWork();
    };
  }, [refreshRecentJobs, stopPendingWork]);

  const cancel = useCallback(() => {
    stopPendingWork();
    setIsLoading(false);
  }, [stopPendingWork]);

  const clearError = useCallback(() => {
    setError(null);
  }, []);

  const loadJobResult = useCallback(
    async (jobId: string) => {
      stopPendingWork();
      const controller = new AbortController();
      abortRef.current = controller;

      setIsLoading(true);
      setError(null);

      try {
        const [jobStatus, jobResult] = await Promise.all([
          fetchJobStatus(jobId, controller.signal),
          fetchJobResult(jobId, controller.signal),
        ]);
        if (controller.signal.aborted) return;
        setActiveJob(jobStatus);
        setResult(jobResult);
      } catch (err) {
        if (controller.signal.aborted) return;
        setError(toErrorDetail(err));
      } finally {
        if (!controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    },
    [stopPendingWork],
  );

  const pollUntilComplete = useCallback(
    async (jobId: string, controller: AbortController): Promise<void> => {
      while (!controller.signal.aborted) {
        const status = await fetchJobStatus(jobId, controller.signal);
        if (controller.signal.aborted) return;
        setActiveJob(status);

        if (status.status === "completed") {
          const completedResult = await fetchJobResult(jobId, controller.signal);
          if (controller.signal.aborted) return;
          setResult(completedResult);
          setIsLoading(false);
          void refreshRecentJobs();
          return;
        }

        if (status.status === "failed") {
          setError(
            status.error ?? {
              code: "JOB_FAILED",
              message: "Background analysis job failed.",
              details: null,
            },
          );
          setIsLoading(false);
          void refreshRecentJobs();
          return;
        }

        await new Promise<void>((resolve) => {
          const handleAbort = () => {
            if (pollTimerRef.current !== null) {
              window.clearTimeout(pollTimerRef.current);
              pollTimerRef.current = null;
            }
            resolve();
          };
          controller.signal.addEventListener("abort", handleAbort, { once: true });
          pollTimerRef.current = window.setTimeout(() => {
            pollTimerRef.current = null;
            controller.signal.removeEventListener("abort", handleAbort);
            resolve();
          }, pollIntervalMs);
        });
      }
    },
    [pollIntervalMs, refreshRecentJobs],
  );

  const runAnalysis = useCallback(
    async (request: AnalysisRequest) => {
      stopPendingWork();
      const controller = new AbortController();
      abortRef.current = controller;

      setIsLoading(true);
      setError(null);

      try {
        if (effectiveMode === "sync") {
          setActiveJob(null);
          const syncResult = await runSyncAnalysis(request, controller.signal);
          if (controller.signal.aborted) return;
          setResult(syncResult);
          setIsLoading(false);
          return;
        }

        const initialJob = await submitAnalysisJob(request, controller.signal);
        if (controller.signal.aborted) return;
        setActiveJob(initialJob);
        void refreshRecentJobs();
        await pollUntilComplete(initialJob.job_id, controller);
      } catch (err) {
        if (controller.signal.aborted) return;
        setError(toErrorDetail(err));
        setIsLoading(false);
        void refreshRecentJobs();
      }
    },
    [effectiveMode, pollUntilComplete, refreshRecentJobs, stopPendingWork],
  );

  const partialIssues = useMemo(
    () => (result ? collectPartialIssues(result) : []),
    [result],
  );

  return {
    mode: effectiveMode,
    setMode,
    isLoading,
    activeJob,
    recentJobs,
    result,
    error,
    partialIssues,
    runAnalysis,
    loadJobResult,
    refreshRecentJobs,
    cancel,
    clearError,
  };
}
