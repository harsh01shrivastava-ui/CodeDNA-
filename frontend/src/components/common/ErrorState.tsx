import { AlertCircle, RefreshCw, X } from "lucide-react";
import type { ErrorDetail } from "../../types/api.ts";

export interface ErrorStateProps {
  error: ErrorDetail;
  onRetry?: () => void;
  onDismiss?: () => void;
}

/**
 * Displays standardized backend or network errors with code, message, and optional details.
 */
export function ErrorState({ error, onRetry, onDismiss }: ErrorStateProps) {
  const showDetails =
    error.details !== null &&
    error.details !== undefined &&
    (typeof error.details !== "string" || error.details.trim().length > 0);

  return (
    <div
      role="alert"
      className="rounded-xl border border-red-500/30 bg-red-500/10 p-5 text-red-900 dark:text-red-200"
    >
      <div className="flex items-start gap-3">
        <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-red-600 dark:text-red-400" />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-semibold">Analysis Error</h3>
            <span className="rounded border border-red-500/30 bg-red-500/15 px-1.5 py-0.5 font-mono text-[11px]">
              {error.code}
            </span>
          </div>
          <p className="mt-1 text-sm opacity-95">{error.message}</p>

          {error.code === "NETWORK_ERROR" && (
            <p className="mt-2 font-mono text-xs opacity-80">
              Hint: start the backend with{" "}
              <code>
                .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
              </code>
            </p>
          )}

          {error.code === "INVALID_GITHUB_URL" && (
            <p className="mt-2 text-xs opacity-85">
              Expected format:{" "}
              <code className="font-mono">
                https://github.com/owner/repository
              </code>{" "}
              (or ending in <code className="font-mono">.git</code>), without
              credentials or extra path segments.
            </p>
          )}

          {error.code === "GITHUB_REPOSITORY_NOT_FOUND" && (
            <p className="mt-2 text-xs opacity-85">
              Verify the URL spelling and confirm the repository is public.
            </p>
          )}

          {showDetails && (
            <pre className="mt-3 max-h-40 overflow-auto rounded-lg border border-red-500/20 bg-black/10 p-2.5 font-mono text-xs dark:bg-black/30">
              {typeof error.details === "string"
                ? error.details
                : JSON.stringify(error.details, null, 2)}
            </pre>
          )}

          {(onRetry || onDismiss) && (
            <div className="mt-3 flex flex-wrap items-center gap-2">
              {onRetry && (
                <button
                  type="button"
                  onClick={onRetry}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-red-500/40 bg-red-500/20 px-3 py-1.5 text-xs font-medium transition-opacity hover:opacity-90"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  Retry
                </button>
              )}
              {onDismiss && (
                <button
                  type="button"
                  onClick={onDismiss}
                  className="inline-flex items-center gap-1 rounded-lg border border-red-500/25 px-3 py-1.5 text-xs font-medium opacity-80 transition-opacity hover:opacity-100"
                >
                  <X className="h-3.5 w-3.5" />
                  Dismiss
                </button>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
