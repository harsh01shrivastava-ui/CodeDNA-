import {
  Activity,
  AlertTriangle,
  Boxes,
  Clock,
  FileWarning,
  FunctionSquare,
  Layers,
} from "lucide-react";
import { useMemo, useState } from "react";
import { ComplexityDistributionChart } from "../components/charts/ComplexityDistributionChart.tsx";
import { DataTable, type DataTableColumn } from "../components/common/DataTable.tsx";
import { EmptyState } from "../components/common/EmptyState.tsx";
import { KpiCard } from "../components/common/KpiCard.tsx";
import { SectionCard } from "../components/common/SectionCard.tsx";
import { SeverityBadge } from "../components/common/SeverityBadge.tsx";
import type { ComplexityReport, FileComplexityResult } from "../types/api.ts";
import { formatNumber, formatShortPath } from "../utils/format.ts";

export interface ComplexityViewProps {
  complexity: ComplexityReport | null;
}

type FilterMode = "all" | "flagged" | "complex" | "long";

interface CallableRow {
  id: string;
  file_path: string;
  qualified_name: string;
  kind: "function" | "method";
  is_async: boolean;
  start_line: number;
  end_line: number;
  line_count: number;
  cyclomatic_complexity: number;
  is_complex: boolean;
  is_long: boolean;
}

function buildRowsFromReport(report: ComplexityReport): {
  rows: CallableRow[];
  errorFiles: FileComplexityResult[];
} {
  const errorFiles: FileComplexityResult[] = [];

  if (report.files && report.files.length > 0) {
    const rows: CallableRow[] = [];
    for (const file of report.files) {
      if (file.status !== "ok") {
        errorFiles.push(file);
        continue;
      }
      for (const fn of file.functions) {
        rows.push({
          id: `${file.file_path}:${fn.qualified_name}:${fn.start_line}`,
          file_path: file.file_path,
          qualified_name: fn.qualified_name,
          kind: fn.kind,
          is_async: fn.is_async,
          start_line: fn.start_line,
          end_line: fn.end_line,
          line_count: fn.line_count,
          cyclomatic_complexity: fn.cyclomatic_complexity,
          is_complex: fn.is_complex,
          is_long: fn.is_long,
        });
      }
    }
    return { rows, errorFiles };
  }

  // Fallback when `include_file_details: false` was requested: merge flagged lists.
  const merged = new Map<string, CallableRow>();
  for (const item of report.complex_functions) {
    const key = `${item.file_path}:${item.qualified_name}:${item.start_line}`;
    merged.set(key, {
      id: key,
      file_path: item.file_path,
      qualified_name: item.qualified_name,
      kind: item.kind,
      is_async: false,
      start_line: item.start_line,
      end_line: item.end_line,
      line_count: item.end_line - item.start_line + 1,
      cyclomatic_complexity: item.cyclomatic_complexity,
      is_complex: true,
      is_long: false,
    });
  }
  for (const item of report.long_functions) {
    const key = `${item.file_path}:${item.qualified_name}:${item.start_line}`;
    const existing = merged.get(key);
    if (existing) {
      existing.is_long = true;
      existing.line_count = item.line_count;
    } else {
      merged.set(key, {
        id: key,
        file_path: item.file_path,
        qualified_name: item.qualified_name,
        kind: item.kind,
        is_async: false,
        start_line: item.start_line,
        end_line: item.end_line,
        line_count: item.line_count,
        cyclomatic_complexity: 0,
        is_complex: false,
        is_long: true,
      });
    }
  }
  return { rows: Array.from(merged.values()), errorFiles };
}

/**
 * Code complexity view displaying KPIs, distribution histogram,
 * searchable/sortable function table with filters, and syntax error details.
 */
export function ComplexityView({ complexity }: ComplexityViewProps) {
  const [filter, setFilter] = useState<FilterMode>("all");

  const { rows: allRows, errorFiles } = useMemo(
    () =>
      complexity
        ? buildRowsFromReport(complexity)
        : { rows: [], errorFiles: [] },
    [complexity],
  );

  const filteredRows = useMemo(() => {
    switch (filter) {
      case "complex":
        return allRows.filter((row) => row.is_complex);
      case "long":
        return allRows.filter((row) => row.is_long);
      case "flagged":
        return allRows.filter((row) => row.is_complex || row.is_long);
      default:
        return allRows;
    }
  }, [allRows, filter]);

  const columns: DataTableColumn<CallableRow>[] = useMemo(
    () => [
      {
        key: "qualified_name",
        header: "Function / Method",
        sortValue: (row) => row.qualified_name,
        render: (row) => (
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="font-mono font-medium">
                {row.qualified_name}
              </span>
              {row.is_async && <SeverityBadge variant="info" label="async" />}
            </div>
            <span
              className="font-mono text-[11px]"
              style={{ color: "var(--text-muted)" }}
              title={row.file_path}
            >
              {formatShortPath(row.file_path, 44)}:{row.start_line}
            </span>
          </div>
        ),
      },
      {
        key: "kind",
        header: "Kind",
        sortValue: (row) => row.kind,
        render: (row) => (
          <SeverityBadge
            variant={row.kind === "method" ? "neutral" : "info"}
            label={row.kind}
          />
        ),
      },
      {
        key: "line_count",
        header: "Lines",
        align: "right",
        sortValue: (row) => row.line_count,
        render: (row) => (
          <span
            className={`font-mono ${row.is_long ? "font-semibold text-amber-500" : ""}`}
          >
            {formatNumber(row.line_count)}
          </span>
        ),
      },
      {
        key: "cyclomatic_complexity",
        header: "Complexity",
        align: "right",
        sortValue: (row) => row.cyclomatic_complexity,
        render: (row) => (
          <span
            className={`font-mono font-semibold ${
              row.is_complex
                ? "text-red-500 dark:text-red-400"
                : row.cyclomatic_complexity >= 7
                  ? "text-amber-600 dark:text-amber-400"
                  : "text-emerald-600 dark:text-emerald-400"
            }`}
          >
            {row.cyclomatic_complexity > 0
              ? formatNumber(row.cyclomatic_complexity)
              : "—"}
          </span>
        ),
      },
      {
        key: "flags",
        header: "Flags",
        sortValue: (row) => Number(row.is_complex) * 2 + Number(row.is_long),
        render: (row) => {
          if (!row.is_complex && !row.is_long) {
            return <SeverityBadge variant="success" label="OK" />;
          }
          return (
            <div className="flex flex-wrap gap-1">
              {row.is_complex && (
                <SeverityBadge variant="critical" label="Complex" />
              )}
              {row.is_long && <SeverityBadge variant="warning" label="Long" />}
            </div>
          );
        },
      },
    ],
    [],
  );

  if (!complexity) {
    return (
      <EmptyState
        title="Complexity data not available"
        description="The Complexity Analyzer module was not included in this analysis run."
        icon={<Activity className="h-6 w-6" />}
      />
    );
  }

  const filterButtons: { id: FilterMode; label: string; count: number }[] = [
    { id: "all", label: "All", count: allRows.length },
    {
      id: "flagged",
      label: "Flagged",
      count: allRows.filter((r) => r.is_complex || r.is_long).length,
    },
    {
      id: "complex",
      label: "Complex",
      count: allRows.filter((r) => r.is_complex).length,
    },
    {
      id: "long",
      label: "Long",
      count: allRows.filter((r) => r.is_long).length,
    },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1
          className="text-xl font-semibold tracking-tight"
          style={{ color: "var(--text-primary)" }}
        >
          Complexity Analysis
        </h1>
        <p className="mt-0.5 text-xs" style={{ color: "var(--text-muted)" }}>
          Thresholds: complexity &gt; {complexity.complexity_threshold} • length
          &gt; {complexity.long_function_threshold} lines
        </p>
      </div>

      {/* KPI cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <KpiCard
          label="Functions"
          value={formatNumber(complexity.total_functions)}
          icon={<FunctionSquare className="h-4 w-4" />}
        />
        <KpiCard
          label="Methods"
          value={formatNumber(complexity.total_methods)}
          icon={<Layers className="h-4 w-4" />}
        />
        <KpiCard
          label="Classes"
          value={formatNumber(complexity.total_classes)}
          icon={<Boxes className="h-4 w-4" />}
        />
        <KpiCard
          label="Complex Flagged"
          value={formatNumber(complexity.complex_functions.length)}
          subtext={`> ${complexity.complexity_threshold} branches`}
          icon={<AlertTriangle className="h-4 w-4" />}
          tone={complexity.complex_functions.length > 0 ? "danger" : "success"}
        />
        <KpiCard
          label="Long Flagged"
          value={formatNumber(complexity.long_functions.length)}
          subtext={`> ${complexity.long_function_threshold} lines`}
          icon={<Clock className="h-4 w-4" />}
          tone={complexity.long_functions.length > 0 ? "warning" : "success"}
        />
      </div>

      {/* Distribution chart */}
      <SectionCard
        title="Cyclomatic Complexity Distribution"
        description="Number of analyzed Python functions and methods per complexity bucket"
      >
        <ComplexityDistributionChart
          functions={allRows}
          threshold={complexity.complexity_threshold}
        />
      </SectionCard>

      {/* Searchable, sortable table */}
      <SectionCard
        title="Functions & Methods"
        description="Click column headers to sort or filter by complexity and line length"
        noPadding
      >
        <DataTable
          rows={filteredRows}
          columns={columns}
          getRowKey={(row) => row.id}
          initialSortKey="cyclomatic_complexity"
          initialSortDirection="desc"
          searchPlaceholder="Search function or file path…"
          searchFilter={(row, q) =>
            row.qualified_name.toLowerCase().includes(q) ||
            row.file_path.toLowerCase().includes(q)
          }
          emptyMessage="No functions match the current filter."
          toolbarExtra={
            <div
              className="flex items-center rounded-lg border p-0.5"
              style={{
                backgroundColor: "var(--surface-canvas)",
                borderColor: "var(--border-subtle)",
              }}
              role="group"
              aria-label="Filter functions"
            >
              {filterButtons.map((btn) => {
                const active = filter === btn.id;
                return (
                  <button
                    key={btn.id}
                    type="button"
                    onClick={() => setFilter(btn.id)}
                    className={`rounded-md px-2 py-1 text-[11px] font-medium transition-colors ${
                      active ? "bg-blue-600 text-white" : "opacity-80 hover:opacity-100"
                    }`}
                    style={active ? undefined : { color: "var(--text-secondary)" }}
                  >
                    {btn.label} ({btn.count})
                  </button>
                );
              })}
            </div>
          }
        />
      </SectionCard>

      {/* Syntax/read error files */}
      {(errorFiles.length > 0 || complexity.error_files > 0) && (
        <SectionCard
          title="Files With Parse or Read Errors"
          description={`${complexity.error_files} file(s) could not be parsed cleanly into an AST`}
          actions={<SeverityBadge variant="warning" label="Partial" />}
        >
          {errorFiles.length === 0 ? (
            <p className="text-xs" style={{ color: "var(--text-muted)" }}>
              Detailed file list was omitted. Re-run with file details enabled to inspect errors.
            </p>
          ) : (
            <ul className="space-y-2">
              {errorFiles.map((file) => (
                <li
                  key={file.file_path}
                  className="flex items-start gap-2.5 rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs"
                >
                  <FileWarning className="mt-0.5 h-4 w-4 shrink-0 text-amber-500" />
                  <div className="min-w-0">
                    <p
                      className="font-mono font-medium"
                      style={{ color: "var(--text-primary)" }}
                    >
                      {file.file_path}
                      {file.error?.line ? ` (line ${file.error.line})` : ""}
                    </p>
                    <p
                      className="mt-0.5"
                      style={{ color: "var(--text-secondary)" }}
                    >
                      {file.error
                        ? `${file.error.type}: ${file.error.message}`
                        : `Status: ${file.status}`}
                    </p>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </SectionCard>
      )}
    </div>
  );
}
