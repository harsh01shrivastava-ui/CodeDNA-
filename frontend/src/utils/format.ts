/**
 * Formatting helpers shared across charts, tables, and KPI cards.
 */

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  return value.toLocaleString("en-US");
}

export function formatDecimal(
  value: number | null | undefined,
  decimals = 1,
): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  return value.toFixed(decimals);
}

export function formatPercent(
  ratio: number | null | undefined,
  decimals = 1,
): string {
  if (ratio === null || ratio === undefined || Number.isNaN(ratio)) {
    return "—";
  }
  return `${(ratio * 100).toFixed(decimals)}%`;
}

export function formatDurationMs(ms: number | null | undefined): string {
  if (ms === null || ms === undefined || Number.isNaN(ms)) {
    return "—";
  }
  if (ms < 1000) {
    return `${ms} ms`;
  }
  return `${(ms / 1000).toFixed(2)} s`;
}

export function formatIsoDate(iso: string | null | undefined): string {
  if (!iso) {
    return "—";
  }
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return iso;
  }
  return date.toLocaleString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatShortPath(filePath: string, maxLength = 42): string {
  if (filePath.length <= maxLength) {
    return filePath;
  }
  const parts = filePath.split("/");
  if (parts.length <= 2) {
    return `…${filePath.slice(-(maxLength - 1))}`;
  }
  return `…/${parts.slice(-2).join("/")}`;
}

const STAGE_LABELS: Record<string, string> = {
  queued: "Queued",
  starting: "Starting analysis",
  cloning: "Cloning GitHub repository",
  scanning: "Scanning repository files",
  complexity: "Analyzing code complexity",
  dependencies: "Mapping dependencies",
  evolution: "Inspecting Git history",
  debt: "Evaluating technical debt",
  completed: "Completed",
  failed: "Failed",
};

export function formatJobStage(stage: string | null | undefined): string {
  if (!stage) {
    return "Waiting";
  }
  return STAGE_LABELS[stage] ?? stage;
}
