import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Code2,
  Files,
  GitCommitHorizontal,
  Network,
  ShieldAlert,
} from "lucide-react";
import { LanguageChart } from "../components/charts/LanguageChart.tsx";
import { LineBreakdownChart } from "../components/charts/LineBreakdownChart.tsx";
import { KpiCard } from "../components/common/KpiCard.tsx";
import { SectionCard } from "../components/common/SectionCard.tsx";
import { SeverityBadge } from "../components/common/SeverityBadge.tsx";
import type { ViewId } from "../components/layout/Sidebar.tsx";
import type { DebtFinding, FullAnalysisResponse } from "../types/api.ts";
import {
  formatDecimal,
  formatDurationMs,
  formatIsoDate,
  formatNumber,
  formatShortPath,
} from "../utils/format.ts";

export interface OverviewViewProps {
  data: FullAnalysisResponse;
  onNavigate: (view: ViewId) => void;
}

interface AlertRow {
  id: string;
  severity: "critical" | "high" | "warning" | "info";
  title: string;
  description: string;
  target: ViewId;
  actionLabel: string;
}

function getDebtTone(
  grade: string | null,
): "default" | "success" | "warning" | "danger" {
  if (!grade) return "default";
  if (grade === "A") return "success";
  if (grade === "B" || grade === "C") return "warning";
  return "danger";
}

function pickTopDebtFindings(findings: DebtFinding[]): DebtFinding[] {
  const rank: Record<string, number> = {
    critical: 0,
    high: 1,
    medium: 2,
    low: 3,
  };
  return [...findings]
    .sort((a, b) => {
      const sevDiff = (rank[a.severity] ?? 4) - (rank[b.severity] ?? 4);
      if (sevDiff !== 0) return sevDiff;
      return b.points - a.points;
    })
    .slice(0, 5);
}

/**
 * Executive repository overview dashboard built strictly from live FullAnalysisResponse data.
 */
export function OverviewView({ data, onNavigate }: OverviewViewProps) {
  const { summary, scan, complexity, dependencies, evolution, debt } = data;
  const lineMetrics = complexity?.line_metrics ?? debt?.line_metrics ?? null;

  const alerts: AlertRow[] = [];

  if (dependencies && dependencies.circular_dependencies.length > 0) {
    alerts.push({
      id: "cycles",
      severity: "critical",
      title: `${dependencies.circular_dependencies.length} circular dependenc${dependencies.circular_dependencies.length === 1 ? "y" : "ies"} detected`,
      description:
        "Circular imports can make modules harder to refactor, test, and initialize cleanly.",
      target: "dependencies",
      actionLabel: "Inspect Graph",
    });
  }

  if (evolution && evolution.status !== "ok") {
    alerts.push({
      id: "git-status",
      severity: "warning",
      title: `Git evolution status: ${evolution.status.replace(/_/g, " ")}`,
      description:
        evolution.error?.message ??
        "Commit history and hotspot metrics are unavailable for this repository.",
      target: "evolution",
      actionLabel: "View Evolution",
    });
  }

  const parseErrorCount =
    (complexity?.error_files ?? 0) + (scan?.errors.length ?? 0);
  if (parseErrorCount > 0) {
    alerts.push({
      id: "parse-errors",
      severity: "warning",
      title: `${formatNumber(parseErrorCount)} file or path error${parseErrorCount === 1 ? "" : "s"} encountered`,
      description:
        "Some files had syntax errors or could not be read. Remaining files were analyzed normally.",
      target: "complexity",
      actionLabel: "Review Errors",
    });
  }

  const criticalDebtCount = debt?.findings_by_severity.critical ?? 0;
  const highDebtCount = debt?.findings_by_severity.high ?? 0;
  if (criticalDebtCount > 0 || highDebtCount > 0) {
    alerts.push({
      id: "debt-alerts",
      severity: criticalDebtCount > 0 ? "critical" : "high",
      title: `${criticalDebtCount} critical and ${highDebtCount} high severity debt findings`,
      description:
        "Prioritize high-complexity functions, large modules, and duplicated code blocks.",
      target: "debt",
      actionLabel: "View Findings",
    });
  }

  const topFindings = debt ? pickTopDebtFindings(debt.findings) : [];
  const totalCallables =
    summary.total_functions !== null || summary.total_methods !== null
      ? (summary.total_functions ?? 0) + (summary.total_methods ?? 0)
      : null;

  return (
    <div className="space-y-6">
      {/* Header metadata bar */}
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <h1
            className="text-xl font-semibold tracking-tight"
            style={{ color: "var(--text-primary)" }}
          >
            Repository Overview
          </h1>
          <p
            className="mt-0.5 truncate font-mono text-xs"
            style={{ color: "var(--text-muted)" }}
            title={data.repository_path}
          >
            {data.repository_path}
          </p>
        </div>
        <div
          className="flex flex-wrap items-center gap-2 text-xs"
          style={{ color: "var(--text-muted)" }}
        >
          <span>Analyzed {formatIsoDate(data.generated_at)}</span>
          <SeverityBadge
            variant="info"
            label={formatDurationMs(data.duration_ms)}
          />
        </div>
      </div>

      {/* Primary KPI Grid */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
        <KpiCard
          label="Total Files"
          value={formatNumber(summary.total_files)}
          subtext={`${formatNumber(summary.total_folders)} folders • ${formatNumber(summary.python_files)} Python files`}
          icon={<Files className="h-4 w-4" />}
          tone="accent"
        />
        <KpiCard
          label="Code Lines"
          value={formatNumber(summary.code_lines)}
          subtext={
            lineMetrics
              ? `${formatNumber(lineMetrics.comment_lines)} comments • ${formatNumber(lineMetrics.blank_lines)} blank`
              : "Line breakdown unavailable"
          }
          icon={<Code2 className="h-4 w-4" />}
        />
        <KpiCard
          label="Functions & Methods"
          value={formatNumber(totalCallables)}
          subtext={`${formatNumber(summary.total_functions)} functions • ${formatNumber(summary.total_methods)} methods • ${formatNumber(summary.total_classes)} classes`}
          icon={<Activity className="h-4 w-4" />}
        />
        <KpiCard
          label="Dependency Edges"
          value={formatNumber(summary.dependency_edges)}
          subtext={`${formatNumber(summary.circular_dependencies)} circular dependenc${summary.circular_dependencies === 1 ? "y" : "ies"}`}
          icon={<Network className="h-4 w-4" />}
          tone={
            (summary.circular_dependencies ?? 0) > 0 ? "danger" : "default"
          }
        />
        <KpiCard
          label="Git Commits"
          value={formatNumber(summary.total_commits)}
          subtext={`Status: ${summary.git_status ?? "not run"} • ${formatNumber(summary.hotspots)} hotspot${summary.hotspots === 1 ? "" : "s"}`}
          icon={<GitCommitHorizontal className="h-4 w-4" />}
          tone={summary.git_status && summary.git_status !== "ok" ? "warning" : "default"}
        />
        <KpiCard
          label="Technical Debt Score"
          value={
            summary.debt_score !== null
              ? formatDecimal(summary.debt_score, 1)
              : "—"
          }
          subtext={`${formatNumber(summary.total_debt_findings)} finding${summary.total_debt_findings === 1 ? "" : "s"} (0 = minimal debt)`}
          icon={<ShieldAlert className="h-4 w-4" />}
          tone={getDebtTone(summary.debt_grade)}
          badge={
            summary.debt_grade ? (
              <SeverityBadge
                variant={
                  summary.debt_grade === "A"
                    ? "success"
                    : summary.debt_grade === "B" || summary.debt_grade === "C"
                      ? "warning"
                      : "critical"
                }
                label={`Grade ${summary.debt_grade}`}
              />
            ) : undefined
          }
        />
      </div>

      {/* Charts row */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <SectionCard
          title="Language Distribution"
          description="Non-ignored files grouped by detected language"
          actions={
            <button
              type="button"
              onClick={() => onNavigate("files")}
              className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:underline dark:text-blue-400"
            >
              Browse files
              <ArrowRight className="h-3 w-3" />
            </button>
          }
        >
          <LanguageChart languageCounts={scan?.language_counts ?? {}} />
        </SectionCard>

        <SectionCard
          title="Line Breakdown"
          description="Code, comment, and blank line totals across analyzed Python files"
          actions={
            <button
              type="button"
              onClick={() => onNavigate("complexity")}
              className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:underline dark:text-blue-400"
            >
              View complexity
              <ArrowRight className="h-3 w-3" />
            </button>
          }
        >
          <LineBreakdownChart lineMetrics={lineMetrics} />
        </SectionCard>
      </div>

      {/* Alerts & Top Debt Findings */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <SectionCard
          title="Repository Health Alerts"
          description="Key issues detected across analysis modules"
        >
          {alerts.length === 0 ? (
            <div className="flex items-center gap-2.5 text-sm text-emerald-600 dark:text-emerald-400">
              <SeverityBadge variant="success" label="Healthy" />
              <span>No critical structural, Git, or parsing alerts detected.</span>
            </div>
          ) : (
            <ul className="space-y-3">
              {alerts.map((alert) => (
                <li
                  key={alert.id}
                  className="flex flex-wrap items-start justify-between gap-3 rounded-lg border p-3"
                  style={{
                    backgroundColor: "var(--surface-canvas)",
                    borderColor: "var(--border-subtle)",
                  }}
                >
                  <div className="flex min-w-0 flex-1 items-start gap-2.5">
                    <AlertTriangle
                      className="mt-0.5 h-4 w-4 shrink-0"
                      style={{
                        color:
                          alert.severity === "critical"
                            ? "#ef4444"
                            : alert.severity === "high"
                              ? "#f97316"
                              : "#f59e0b",
                      }}
                    />
                    <div className="min-w-0">
                      <p
                        className="text-xs font-semibold"
                        style={{ color: "var(--text-primary)" }}
                      >
                        {alert.title}
                      </p>
                      <p
                        className="mt-0.5 text-xs"
                        style={{ color: "var(--text-muted)" }}
                      >
                        {alert.description}
                      </p>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => onNavigate(alert.target)}
                    className="inline-flex shrink-0 items-center gap-1 rounded-md border px-2.5 py-1 text-xs font-medium transition-opacity hover:opacity-85"
                    style={{
                      backgroundColor: "var(--surface-panel)",
                      borderColor: "var(--border-subtle)",
                      color: "var(--text-primary)",
                    }}
                  >
                    {alert.actionLabel}
                    <ArrowRight className="h-3 w-3" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </SectionCard>

        <SectionCard
          title="Priority Technical Debt"
          description="Highest-impact findings ordered by severity and points"
          actions={
            <button
              type="button"
              onClick={() => onNavigate("debt")}
              className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:underline dark:text-blue-400"
            >
              All findings
              <ArrowRight className="h-3 w-3" />
            </button>
          }
        >
          {topFindings.length === 0 ? (
            <p className="text-sm" style={{ color: "var(--text-muted)" }}>
              No technical debt findings were reported for this repository.
            </p>
          ) : (
            <ul className="space-y-2.5">
              {topFindings.map((finding) => (
                <li
                  key={finding.finding_id}
                  className="flex items-start justify-between gap-3 rounded-lg border p-3"
                  style={{
                    backgroundColor: "var(--surface-canvas)",
                    borderColor: "var(--border-subtle)",
                  }}
                >
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <SeverityBadge variant={finding.severity} />
                      <span
                        className="font-mono text-[11px]"
                        style={{ color: "var(--text-muted)" }}
                      >
                        {finding.category.replace(/_/g, " ")}
                      </span>
                    </div>
                    <p
                      className="mt-1 truncate font-mono text-xs"
                      style={{ color: "var(--text-primary)" }}
                      title={finding.file_path}
                    >
                      {formatShortPath(finding.file_path, 48)}
                      {finding.symbol ? ` → ${finding.symbol}` : ""}
                    </p>
                  </div>
                  <span
                    className="shrink-0 font-mono text-xs font-semibold"
                    style={{ color: "var(--text-secondary)" }}
                  >
                    +{finding.points} pts
                  </span>
                </li>
              ))}
            </ul>
          )}
        </SectionCard>
      </div>
    </div>
  );
}
