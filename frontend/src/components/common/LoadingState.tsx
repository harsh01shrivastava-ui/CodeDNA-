import { CheckCircle2, Circle, Loader2 } from "lucide-react";
import type { JobStatusResponse } from "../../types/api.ts";
import { formatJobStage } from "../../utils/format.ts";

const LOCAL_PIPELINE_STAGES = [
  "scanning",
  "complexity",
  "dependencies",
  "evolution",
  "debt",
] as const;

const GITHUB_PIPELINE_STAGES = ["cloning", ...LOCAL_PIPELINE_STAGES] as const;

export interface LoadingStateProps {
  activeJob?: JobStatusResponse | null;
  onCancel?: () => void;
}

/**
 * Displays live stage progress for background jobs alongside loading skeleton cards.
 */
export function LoadingState({ activeJob, onCancel }: LoadingStateProps) {
  const isRemoteJob =
    activeJob?.stage === "cloning" ||
    Boolean(activeJob?.repository_path.startsWith("https://"));
  const pipelineStages: readonly string[] = isRemoteJob
    ? GITHUB_PIPELINE_STAGES
    : LOCAL_PIPELINE_STAGES;

  const currentStageIndex = activeJob?.stage
    ? pipelineStages.indexOf(activeJob.stage)
    : -1;
  const isCompleted = activeJob?.status === "completed";

  return (
    <div className="space-y-6" aria-busy="true" aria-live="polite">
      <div
        className="rounded-xl border p-5"
        style={{
          backgroundColor: "var(--surface-panel)",
          borderColor: "var(--border-subtle)",
        }}
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Loader2
              className="h-5 w-5 animate-spin"
              style={{ color: "var(--accent-primary)" }}
            />
            <div>
              <p
                className="text-sm font-semibold"
                style={{ color: "var(--text-primary)" }}
              >
                {activeJob
                  ? formatJobStage(activeJob.stage)
                  : "Running repository analysis…"}
              </p>
              <p
                className="font-mono text-xs"
                style={{ color: "var(--text-muted)" }}
              >
                {activeJob
                  ? `Job ${activeJob.job_id.slice(0, 8)} • ${activeJob.status}`
                  : "Synchronous request in progress"}
              </p>
            </div>
          </div>
          {onCancel && (
            <button
              type="button"
              onClick={onCancel}
              className="rounded-lg border px-3 py-1.5 text-xs font-medium transition-opacity hover:opacity-90"
              style={{
                backgroundColor: "var(--surface-muted)",
                borderColor: "var(--border-subtle)",
                color: "var(--text-secondary)",
              }}
            >
              Cancel
            </button>
          )}
        </div>

        {activeJob && (
          <div
            className={`mt-5 grid grid-cols-2 gap-2 ${
              isRemoteJob ? "sm:grid-cols-6" : "sm:grid-cols-5"
            }`}
          >
            {pipelineStages.map((stage, index) => {
              const done =
                isCompleted || (currentStageIndex > index && currentStageIndex !== -1);
              const current = !isCompleted && currentStageIndex === index;

              return (
                <div
                  key={stage}
                  className="flex items-center gap-2 rounded-lg border px-2.5 py-2 text-xs"
                  style={{
                    backgroundColor: current
                      ? "var(--surface-muted)"
                      : "transparent",
                    borderColor: current
                      ? "var(--accent-primary)"
                      : "var(--border-subtle)",
                    color: done
                      ? "#10b981"
                      : current
                        ? "var(--text-primary)"
                        : "var(--text-muted)",
                  }}
                >
                  {done ? (
                    <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
                  ) : current ? (
                    <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin" />
                  ) : (
                    <Circle className="h-3.5 w-3.5 shrink-0 opacity-50" />
                  )}
                  <span className="truncate capitalize">{stage}</span>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Skeleton KPI row */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: 4 }).map((_, idx) => (
          <div
            key={idx}
            className="h-24 animate-pulse rounded-xl border"
            style={{
              backgroundColor: "var(--surface-panel)",
              borderColor: "var(--border-subtle)",
            }}
          />
        ))}
      </div>

      {/* Skeleton content panels */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div
          className="h-56 animate-pulse rounded-xl border"
          style={{
            backgroundColor: "var(--surface-panel)",
            borderColor: "var(--border-subtle)",
          }}
        />
        <div
          className="h-56 animate-pulse rounded-xl border"
          style={{
            backgroundColor: "var(--surface-panel)",
            borderColor: "var(--border-subtle)",
          }}
        />
      </div>
    </div>
  );
}
