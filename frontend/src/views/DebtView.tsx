import {
  ChevronDown,
  ChevronRight,
  Gauge,
  Lightbulb,
  ShieldAlert,
  X,
} from "lucide-react";
import { useMemo, useState } from "react";
import { DebtBreakdownChart } from "../components/charts/DebtBreakdownChart.tsx";
import { DataTable, type DataTableColumn } from "../components/common/DataTable.tsx";
import { EmptyState } from "../components/common/EmptyState.tsx";
import { KpiCard } from "../components/common/KpiCard.tsx";
import { SectionCard } from "../components/common/SectionCard.tsx";
import { SeverityBadge } from "../components/common/SeverityBadge.tsx";
import type {
  DebtConfidence,
  DebtFinding,
  DebtReport,
  DebtSeverity,
} from "../types/api.ts";
import { formatDecimal, formatNumber, formatShortPath } from "../utils/format.ts";

export interface DebtViewProps {
  debt: DebtReport | null;
}

const SEVERITY_ORDER: Record<DebtSeverity, number> = {
  critical: 4,
  high: 3,
  medium: 2,
  low: 1,
};

function scoreBarColor(grade: string): string {
  if (grade === "A") return "#10b981";
  if (grade === "B") return "#3b82f6";
  if (grade === "C") return "#f59e0b";
  if (grade === "D") return "#f97316";
  return "#ef4444";
}

/**
 * Technical Debt view displaying explainable score/grade/formula,
 * severity & category charts, filterable findings with recommendations,
 * and backend-reported limitations.
 */
export function DebtView({ debt }: DebtViewProps) {
  const [severityFilter, setSeverityFilter] = useState<DebtSeverity | "all">("all");
  const [categoryFilter, setCategoryFilter] = useState<string>("all");
  const [confidenceFilter, setConfidenceFilter] = useState<DebtConfidence | "all">("all");
  const [chartUnit, setChartUnit] = useState<"findings" | "points">("findings");
  const [selectedFinding, setSelectedFinding] = useState<DebtFinding | null>(null);
  const [showLimitations, setShowLimitations] = useState(false);

  const categories = useMemo(
    () => (debt ? Object.keys(debt.findings_by_category).sort() : []),
    [debt],
  );

  const filteredFindings = useMemo(() => {
    if (!debt) return [];
    return debt.findings.filter((finding) => {
      if (severityFilter !== "all" && finding.severity !== severityFilter) {
        return false;
      }
      if (categoryFilter !== "all" && finding.category !== categoryFilter) {
        return false;
      }
      if (confidenceFilter !== "all" && finding.confidence !== confidenceFilter) {
        return false;
      }
      return true;
    });
  }, [debt, severityFilter, categoryFilter, confidenceFilter]);

  const columns: DataTableColumn<DebtFinding>[] = useMemo(
    () => [
      {
        key: "severity",
        header: "Severity",
        sortValue: (row) => SEVERITY_ORDER[row.severity] ?? 0,
        render: (row) => <SeverityBadge variant={row.severity} />,
      },
      {
        key: "category",
        header: "Finding",
        sortValue: (row) => row.category,
        render: (row) => (
          <div className="min-w-0 max-w-md">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="font-mono text-[11px] font-semibold">
                {row.finding_id}
              </span>
              <span
                className="text-xs font-medium capitalize"
                style={{ color: "var(--text-primary)" }}
              >
                {row.category.replace(/_/g, " ")}
              </span>
              <SeverityBadge variant="neutral" label={row.confidence} />
            </div>
            <p
              className="mt-0.5 truncate font-mono text-[11px]"
              style={{ color: "var(--text-muted)" }}
              title={row.file_path}
            >
              {formatShortPath(row.file_path, 42)}
              {row.start_line ? `:${row.start_line}` : ""}
              {row.symbol ? ` • ${row.symbol}` : ""}
            </p>
          </div>
        ),
      },
      {
        key: "metric_value",
        header: "Metric / Limit",
        align: "right",
        sortValue: (row) => row.metric_value,
        render: (row) => (
          <span className="font-mono text-[11px]">
            <strong>{row.metric_value}</strong>{" "}
            <span style={{ color: "var(--text-muted)" }}>
              / {row.threshold}
            </span>
          </span>
        ),
      },
      {
        key: "points",
        header: "Points",
        align: "right",
        sortValue: (row) => row.points,
        render: (row) => (
          <span className="font-mono font-semibold">+{row.points}</span>
        ),
      },
    ],
    [],
  );

  if (!debt) {
    return (
      <EmptyState
        title="Technical debt data not available"
        description="The Technical Debt Analyzer module was not included in this analysis run."
        icon={<ShieldAlert className="h-6 w-6" />}
      />
    );
  }

  const { debt_score: score } = debt;
  const severityData =
    chartUnit === "findings"
      ? debt.findings_by_severity
      : score.points_by_severity;
  const categoryData =
    chartUnit === "findings"
      ? debt.findings_by_category
      : score.points_by_category;

  return (
    <div className="space-y-6">
      <div>
        <h1
          className="text-xl font-semibold tracking-tight"
          style={{ color: "var(--text-primary)" }}
        >
          Technical Debt
        </h1>
        <p className="mt-0.5 text-xs" style={{ color: "var(--text-muted)" }}>
          0 = minimal debt, 100 = critical debt • {formatNumber(debt.analyzed_files)}{" "}
          analyzed file(s) • {formatNumber(debt.error_files)} error file(s)
        </p>
      </div>

      {/* Explainable Score Card */}
      <SectionCard
        title="Explainable Technical Debt Score"
        description="Weighted severity points normalized per 100 lines of Python code"
        actions={
          <SeverityBadge
            variant={
              score.grade === "A"
                ? "success"
                : score.grade === "B" || score.grade === "C"
                  ? "warning"
                  : "critical"
            }
            label={`Grade ${score.grade} • ${score.rating}`}
          />
        }
      >
        <div className="space-y-4">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div className="flex items-baseline gap-2">
              <span
                className="font-mono text-4xl font-bold tracking-tight"
                style={{ color: "var(--text-primary)" }}
              >
                {formatDecimal(score.score, 1)}
              </span>
              <span className="text-sm" style={{ color: "var(--text-muted)" }}>
                / 100
              </span>
            </div>
            <div className="grid grid-cols-3 gap-4 text-right text-xs">
              <div>
                <p style={{ color: "var(--text-muted)" }}>Raw Points</p>
                <p
                  className="font-mono text-sm font-semibold"
                  style={{ color: "var(--text-primary)" }}
                >
                  {formatNumber(score.raw_debt_points)}
                </p>
              </div>
              <div>
                <p style={{ color: "var(--text-muted)" }}>Density / 100 LOC</p>
                <p
                  className="font-mono text-sm font-semibold"
                  style={{ color: "var(--text-primary)" }}
                >
                  {formatDecimal(score.debt_density, 2)}
                </p>
              </div>
              <div>
                <p style={{ color: "var(--text-muted)" }}>Code Lines</p>
                <p
                  className="font-mono text-sm font-semibold"
                  style={{ color: "var(--text-primary)" }}
                >
                  {formatNumber(score.code_lines)}
                </p>
              </div>
            </div>
          </div>

          <div
            className="h-2.5 w-full overflow-hidden rounded-full"
            style={{ backgroundColor: "var(--surface-muted)" }}
          >
            <div
              className="h-full rounded-full transition-all"
              style={{
                width: `${Math.min(100, Math.max(0, score.score))}%`,
                backgroundColor: scoreBarColor(score.grade),
              }}
            />
          </div>

          <div
            className="rounded-lg border px-3 py-2 font-mono text-[11px]"
            style={{
              backgroundColor: "var(--surface-canvas)",
              borderColor: "var(--border-subtle)",
              color: "var(--text-secondary)",
            }}
          >
            <span
              className="mr-2 font-semibold"
              style={{ color: "var(--text-muted)" }}
            >
              Formula:
            </span>
            {score.formula}
          </div>
        </div>
      </SectionCard>

      {/* Summary KPIs */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Total Findings"
          value={formatNumber(debt.total_findings)}
          icon={<ShieldAlert className="h-4 w-4" />}
        />
        <KpiCard
          label="Critical / High"
          value={`${formatNumber(debt.findings_by_severity.critical ?? 0)} / ${formatNumber(debt.findings_by_severity.high ?? 0)}`}
          tone={
            (debt.findings_by_severity.critical ?? 0) > 0
              ? "danger"
              : (debt.findings_by_severity.high ?? 0) > 0
                ? "warning"
                : "success"
          }
          icon={<Gauge className="h-4 w-4" />}
        />
        <KpiCard
          label="Medium"
          value={formatNumber(debt.findings_by_severity.medium ?? 0)}
          tone={(debt.findings_by_severity.medium ?? 0) > 0 ? "warning" : "default"}
        />
        <KpiCard
          label="Low"
          value={formatNumber(debt.findings_by_severity.low ?? 0)}
        />
      </div>

      {/* Breakdown charts */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <SectionCard
          title="Severity Breakdown"
          description={`Distribution of debt ${chartUnit} by severity level`}
          actions={
            <div
              className="flex items-center rounded-lg border p-0.5 text-[11px]"
              style={{
                backgroundColor: "var(--surface-canvas)",
                borderColor: "var(--border-subtle)",
              }}
            >
              <button
                type="button"
                onClick={() => setChartUnit("findings")}
                className={`rounded-md px-2 py-0.5 font-medium ${
                  chartUnit === "findings" ? "bg-blue-600 text-white" : "opacity-75"
                }`}
              >
                Count
              </button>
              <button
                type="button"
                onClick={() => setChartUnit("points")}
                className={`rounded-md px-2 py-0.5 font-medium ${
                  chartUnit === "points" ? "bg-blue-600 text-white" : "opacity-75"
                }`}
              >
                Points
              </button>
            </div>
          }
        >
          <DebtBreakdownChart
            mode="severity"
            dataMap={severityData}
            unitLabel={chartUnit}
          />
        </SectionCard>

        <SectionCard
          title="Category Breakdown"
          description={`Distribution of debt ${chartUnit} across maintainability categories`}
        >
          <DebtBreakdownChart
            mode="category"
            dataMap={categoryData}
            unitLabel={chartUnit}
          />
        </SectionCard>
      </div>

      {/* Selected finding detail card */}
      {selectedFinding && (
        <SectionCard
          title={`${selectedFinding.finding_id} — ${selectedFinding.category.replace(/_/g, " ")}`}
          description={`${selectedFinding.file_path}${selectedFinding.start_line ? `:${selectedFinding.start_line}` : ""}${selectedFinding.end_line && selectedFinding.end_line !== selectedFinding.start_line ? `–${selectedFinding.end_line}` : ""}`}
          actions={
            <div className="flex items-center gap-2">
              <SeverityBadge variant={selectedFinding.severity} />
              <SeverityBadge
                variant="neutral"
                label={`confidence: ${selectedFinding.confidence}`}
              />
              <button
                type="button"
                onClick={() => setSelectedFinding(null)}
                aria-label="Close finding details"
                className="rounded-md p-1 opacity-75 hover:opacity-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          }
        >
          <div className="space-y-3 text-xs">
            <p className="text-sm" style={{ color: "var(--text-primary)" }}>
              {selectedFinding.message}
            </p>
            <div
              className="flex items-start gap-2 rounded-lg border border-blue-500/30 bg-blue-500/10 p-3"
              style={{ color: "var(--text-primary)" }}
            >
              <Lightbulb className="mt-0.5 h-4 w-4 shrink-0 text-blue-500" />
              <div>
                <p className="font-semibold">Recommendation</p>
                <p className="mt-0.5 opacity-90">
                  {selectedFinding.recommendation}
                </p>
              </div>
            </div>
            <div className="flex flex-wrap gap-4 font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
              <span>Metric: {selectedFinding.metric_value}</span>
              <span>Threshold: {selectedFinding.threshold}</span>
              <span>Points: +{selectedFinding.points}</span>
              {selectedFinding.symbol && <span>Symbol: {selectedFinding.symbol}</span>}
            </div>
            {selectedFinding.related_locations.length > 0 && (
              <div>
                <p
                  className="mb-1.5 font-semibold"
                  style={{ color: "var(--text-primary)" }}
                >
                  Related Locations
                </p>
                <ul className="space-y-1">
                  {selectedFinding.related_locations.map((loc, idx) => (
                    <li
                      key={`${loc.file_path}-${loc.start_line}-${idx}`}
                      className="rounded-md border px-2.5 py-1.5 font-mono text-[11px]"
                      style={{
                        backgroundColor: "var(--surface-canvas)",
                        borderColor: "var(--border-subtle)",
                        color: "var(--text-secondary)",
                      }}
                    >
                      {loc.file_path}:{loc.start_line}–{loc.end_line}
                      {loc.symbol ? ` (${loc.symbol})` : ""}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </SectionCard>
      )}

      {/* Findings table */}
      <SectionCard
        title="Debt Findings"
        description="Click any row to view its recommendation and related locations"
        noPadding
      >
        <DataTable
          rows={filteredFindings}
          columns={columns}
          getRowKey={(row) => row.finding_id}
          initialSortKey="severity"
          initialSortDirection="desc"
          pageSize={12}
          onRowClick={(row) => setSelectedFinding(row)}
          searchPlaceholder="Search finding, symbol, or file…"
          searchFilter={(row, q) =>
            row.finding_id.toLowerCase().includes(q) ||
            row.file_path.toLowerCase().includes(q) ||
            row.category.toLowerCase().includes(q) ||
            (row.symbol ?? "").toLowerCase().includes(q) ||
            row.message.toLowerCase().includes(q)
          }
          emptyMessage="No technical debt findings match the current filters."
          toolbarExtra={
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={severityFilter}
                onChange={(e) =>
                  setSeverityFilter(e.target.value as DebtSeverity | "all")
                }
                aria-label="Filter by severity"
                className="rounded-lg border px-2 py-1 text-[11px] outline-none"
                style={{
                  backgroundColor: "var(--surface-canvas)",
                  borderColor: "var(--border-subtle)",
                  color: "var(--text-primary)",
                }}
              >
                <option value="all">All severities</option>
                <option value="critical">Critical</option>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>

              <select
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                aria-label="Filter by category"
                className="rounded-lg border px-2 py-1 text-[11px] outline-none"
                style={{
                  backgroundColor: "var(--surface-canvas)",
                  borderColor: "var(--border-subtle)",
                  color: "var(--text-primary)",
                }}
              >
                <option value="all">All categories</option>
                {categories.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat.replace(/_/g, " ")}
                  </option>
                ))}
              </select>

              <select
                value={confidenceFilter}
                onChange={(e) =>
                  setConfidenceFilter(e.target.value as DebtConfidence | "all")
                }
                aria-label="Filter by confidence"
                className="rounded-lg border px-2 py-1 text-[11px] outline-none"
                style={{
                  backgroundColor: "var(--surface-canvas)",
                  borderColor: "var(--border-subtle)",
                  color: "var(--text-primary)",
                }}
              >
                <option value="all">All confidence</option>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="heuristic">Heuristic</option>
              </select>
            </div>
          }
        />
      </SectionCard>

      {/* Limitations */}
      {debt.limitations.length > 0 && (
        <div
          className="rounded-xl border"
          style={{
            backgroundColor: "var(--surface-panel)",
            borderColor: "var(--border-subtle)",
          }}
        >
          <button
            type="button"
            onClick={() => setShowLimitations((v) => !v)}
            className="flex w-full items-center justify-between px-5 py-3 text-left text-xs font-semibold"
            style={{ color: "var(--text-secondary)" }}
          >
            <span>Known Debt Analysis Limitations ({debt.limitations.length})</span>
            {showLimitations ? (
              <ChevronDown className="h-4 w-4" />
            ) : (
              <ChevronRight className="h-4 w-4" />
            )}
          </button>
          {showLimitations && (
            <ul
              className="list-disc space-y-1.5 border-t px-9 py-3 text-xs"
              style={{
                borderColor: "var(--border-subtle)",
                color: "var(--text-muted)",
              }}
            >
              {debt.limitations.map((item, idx) => (
                <li key={idx}>{item}</li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
