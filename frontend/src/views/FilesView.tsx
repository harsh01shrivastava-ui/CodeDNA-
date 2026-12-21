import {
  ArrowDownLeft,
  ArrowUpRight,
  FileCode2,
  Flame,
  Lightbulb,
  X,
} from "lucide-react";
import { useMemo, useState } from "react";
import { DataTable, type DataTableColumn } from "../components/common/DataTable.tsx";
import { EmptyState } from "../components/common/EmptyState.tsx";
import { SectionCard } from "../components/common/SectionCard.tsx";
import { SeverityBadge } from "../components/common/SeverityBadge.tsx";
import type {
  FileComplexityResult,
  FileDebtResult,
  FileDependencyResult,
  FileEvolutionMetrics,
  FullAnalysisResponse,
  ScanFileInfo,
} from "../types/api.ts";
import {
  formatDecimal,
  formatIsoDate,
  formatNumber,
  formatPercent,
  formatShortPath,
} from "../utils/format.ts";

export interface FilesViewProps {
  data: FullAnalysisResponse;
}

interface UnifiedFileRecord {
  file_path: string;
  language: string;
  extension: string;
  scan?: ScanFileInfo;
  complexity?: FileComplexityResult;
  dependency?: FileDependencyResult;
  dependents: string[];
  evolution?: FileEvolutionMetrics;
  debt?: FileDebtResult;
}

function buildUnifiedFiles(data: FullAnalysisResponse): UnifiedFileRecord[] {
  const map = new Map<string, UnifiedFileRecord>();

  const ensure = (filePath: string): UnifiedFileRecord => {
    let record = map.get(filePath);
    if (!record) {
      record = {
        file_path: filePath,
        language: "Unknown",
        extension: "",
        dependents: [],
      };
      map.set(filePath, record);
    }
    return record;
  };

  for (const file of data.scan?.files ?? []) {
    const rec = ensure(file.relative_path);
    rec.scan = file;
    rec.language = file.language;
    rec.extension = file.extension;
  }

  for (const file of data.complexity?.files ?? []) {
    const rec = ensure(file.file_path);
    rec.complexity = file;
    if (rec.language === "Unknown") rec.language = "Python";
  }

  for (const file of data.dependencies?.files ?? []) {
    const rec = ensure(file.file_path);
    rec.dependency = file;
  }

  // Build reverse dependent index from graph edges.
  for (const edge of data.dependencies?.graph.edges ?? []) {
    const targetRec = ensure(edge.target);
    if (!targetRec.dependents.includes(edge.source)) {
      targetRec.dependents.push(edge.source);
    }
  }

  for (const metric of data.evolution?.file_metrics ?? []) {
    const rec = ensure(metric.file_path);
    rec.evolution = metric;
  }

  for (const file of data.debt?.files ?? []) {
    const rec = ensure(file.file_path);
    rec.debt = file;
  }

  return Array.from(map.values()).sort((a, b) =>
    a.file_path.localeCompare(b.file_path),
  );
}

/**
 * Unified File Explorer merging scanner, complexity, dependency, evolution,
 * and technical debt records by repository-relative file path.
 */
export function FilesView({ data }: FilesViewProps) {
  const [languageFilter, setLanguageFilter] = useState<string>("all");
  const [selectedPath, setSelectedPath] = useState<string | null>(null);

  const unifiedFiles = useMemo(() => buildUnifiedFiles(data), [data]);

  const languages = useMemo(() => {
    const unique = new Set(unifiedFiles.map((f) => f.language));
    return Array.from(unique).sort();
  }, [unifiedFiles]);

  const filteredFiles = useMemo(() => {
    if (languageFilter === "all") return unifiedFiles;
    return unifiedFiles.filter((file) => file.language === languageFilter);
  }, [unifiedFiles, languageFilter]);

  const selectedFile = useMemo(
    () =>
      selectedPath
        ? unifiedFiles.find((file) => file.file_path === selectedPath) ?? null
        : null,
    [unifiedFiles, selectedPath],
  );

  const columns: DataTableColumn<UnifiedFileRecord>[] = useMemo(
    () => [
      {
        key: "file_path",
        header: "File",
        sortValue: (row) => row.file_path,
        render: (row) => (
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="font-mono font-medium" title={row.file_path}>
                {formatShortPath(row.file_path, 40)}
              </span>
              {row.evolution?.is_hotspot && (
                <SeverityBadge variant="critical" label="Hotspot" />
              )}
              {row.complexity?.status === "syntax_error" && (
                <SeverityBadge variant="warning" label="Syntax Error" />
              )}
            </div>
            <span
              className="text-[11px]"
              style={{ color: "var(--text-muted)" }}
            >
              {row.language}
            </span>
          </div>
        ),
      },
      {
        key: "code_lines",
        header: "Code LOC",
        align: "right",
        sortValue: (row) => row.complexity?.line_metrics.code_lines ?? null,
        render: (row) => (
          <span className="font-mono">
            {formatNumber(row.complexity?.line_metrics.code_lines)}
          </span>
        ),
      },
      {
        key: "callables",
        header: "Fn / Cls",
        align: "right",
        sortValue: (row) =>
          row.complexity
            ? row.complexity.summary.function_count +
              row.complexity.summary.method_count
            : null,
        render: (row) =>
          row.complexity ? (
            <span className="font-mono text-[11px]">
              {row.complexity.summary.function_count +
                row.complexity.summary.method_count}{" "}
              / {row.complexity.summary.class_count}
            </span>
          ) : (
            <span style={{ color: "var(--text-muted)" }}>—</span>
          ),
      },
      {
        key: "commits",
        header: "Commits",
        align: "right",
        sortValue: (row) => row.evolution?.commit_count ?? null,
        render: (row) => (
          <span className="font-mono">
            {formatNumber(row.evolution?.commit_count)}
          </span>
        ),
      },
      {
        key: "debt_score",
        header: "Debt",
        align: "right",
        sortValue: (row) => row.debt?.debt_score.score ?? null,
        render: (row) =>
          row.debt ? (
            <div className="inline-flex items-center gap-1.5">
              <span className="font-mono text-[11px]">
                {formatDecimal(row.debt.debt_score.score, 0)}
              </span>
              <SeverityBadge
                variant={
                  row.debt.debt_score.grade === "A"
                    ? "success"
                    : row.debt.debt_score.grade === "B" ||
                        row.debt.debt_score.grade === "C"
                      ? "warning"
                      : "critical"
                }
                label={row.debt.debt_score.grade}
              />
            </div>
          ) : (
            <span style={{ color: "var(--text-muted)" }}>—</span>
          ),
      },
    ],
    [],
  );

  if (unifiedFiles.length === 0) {
    return (
      <EmptyState
        title="No file records available"
        description="Re-run analysis with file details enabled to explore individual files across all modules."
        icon={<FileCode2 className="h-6 w-6" />}
      />
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1
          className="text-xl font-semibold tracking-tight"
          style={{ color: "var(--text-primary)" }}
        >
          File Explorer
        </h1>
        <p className="mt-0.5 text-xs" style={{ color: "var(--text-muted)" }}>
          Unified view across Scanner, Complexity, Dependencies, Git Evolution,
          and Technical Debt • Select any row to inspect details
        </p>
      </div>

      <div
        className={`grid grid-cols-1 gap-4 ${
          selectedFile ? "xl:grid-cols-[1fr_420px]" : ""
        }`}
      >
        <SectionCard
          title="Repository Files"
          description={`${filteredFiles.length} file(s)`}
          noPadding
        >
          <DataTable
            rows={filteredFiles}
            columns={columns}
            getRowKey={(row) => row.file_path}
            initialSortKey="code_lines"
            initialSortDirection="desc"
            pageSize={15}
            onRowClick={(row) => setSelectedPath(row.file_path)}
            searchPlaceholder="Search file path or language…"
            searchFilter={(row, q) =>
              row.file_path.toLowerCase().includes(q) ||
              row.language.toLowerCase().includes(q)
            }
            toolbarExtra={
              <select
                value={languageFilter}
                onChange={(e) => setLanguageFilter(e.target.value)}
                aria-label="Filter files by language"
                className="rounded-lg border px-2 py-1 text-[11px] outline-none"
                style={{
                  backgroundColor: "var(--surface-canvas)",
                  borderColor: "var(--border-subtle)",
                  color: "var(--text-primary)",
                }}
              >
                <option value="all">All languages</option>
                {languages.map((lang) => (
                  <option key={lang} value={lang}>
                    {lang}
                  </option>
                ))}
              </select>
            }
          />
        </SectionCard>

        {selectedFile && (
          <SectionCard
            title="File Inspector"
            description={selectedFile.file_path}
            actions={
              <button
                type="button"
                onClick={() => setSelectedPath(null)}
                aria-label="Close file inspector"
                className="rounded-md p-1 opacity-75 hover:opacity-100"
              >
                <X className="h-4 w-4" />
              </button>
            }
          >
            <div className="max-h-[72vh] space-y-5 overflow-y-auto pr-1 text-xs">
              {/* Basic info */}
              <div className="flex flex-wrap gap-1.5">
                <SeverityBadge variant="info" label={selectedFile.language} />
                {selectedFile.extension && (
                  <SeverityBadge
                    variant="neutral"
                    label={selectedFile.extension}
                  />
                )}
                {selectedFile.evolution?.is_hotspot && (
                  <SeverityBadge variant="critical" label="Hotspot" />
                )}
                {selectedFile.debt && (
                  <SeverityBadge
                    variant={
                      selectedFile.debt.debt_score.grade === "A"
                        ? "success"
                        : selectedFile.debt.debt_score.grade === "B" ||
                            selectedFile.debt.debt_score.grade === "C"
                          ? "warning"
                          : "critical"
                    }
                    label={`Debt ${formatDecimal(selectedFile.debt.debt_score.score, 1)} (${selectedFile.debt.debt_score.grade})`}
                  />
                )}
              </div>

              {/* Line metrics */}
              {selectedFile.complexity && (
                <div>
                  <h3
                    className="mb-2 font-semibold"
                    style={{ color: "var(--text-primary)" }}
                  >
                    Line Metrics
                  </h3>
                  <div className="grid grid-cols-4 gap-2">
                    {[
                      {
                        label: "Total",
                        value: selectedFile.complexity.line_metrics.total_lines,
                      },
                      {
                        label: "Code",
                        value: selectedFile.complexity.line_metrics.code_lines,
                      },
                      {
                        label: "Comment",
                        value: selectedFile.complexity.line_metrics.comment_lines,
                      },
                      {
                        label: "Blank",
                        value: selectedFile.complexity.line_metrics.blank_lines,
                      },
                    ].map((stat) => (
                      <div
                        key={stat.label}
                        className="rounded-lg border p-2 text-center"
                        style={{
                          backgroundColor: "var(--surface-canvas)",
                          borderColor: "var(--border-subtle)",
                        }}
                      >
                        <p
                          className="text-[10px] uppercase"
                          style={{ color: "var(--text-muted)" }}
                        >
                          {stat.label}
                        </p>
                        <p
                          className="font-mono font-semibold"
                          style={{ color: "var(--text-primary)" }}
                        >
                          {formatNumber(stat.value)}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Functions & Classes */}
              {selectedFile.complexity && (
                <div className="space-y-3">
                  {selectedFile.complexity.error && (
                    <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-2.5">
                      <p className="font-semibold text-amber-600 dark:text-amber-400">
                        {selectedFile.complexity.error.type}
                      </p>
                      <p className="mt-0.5">
                        {selectedFile.complexity.error.message}
                      </p>
                    </div>
                  )}

                  {selectedFile.complexity.classes.length > 0 && (
                    <div>
                      <h3
                        className="mb-1.5 font-semibold"
                        style={{ color: "var(--text-primary)" }}
                      >
                        Classes ({selectedFile.complexity.classes.length})
                      </h3>
                      <ul className="space-y-1">
                        {selectedFile.complexity.classes.map((cls) => (
                          <li
                            key={`${cls.qualified_name}:${cls.start_line}`}
                            className="flex items-center justify-between gap-2 rounded-md border px-2.5 py-1.5 font-mono text-[11px]"
                            style={{
                              backgroundColor: "var(--surface-canvas)",
                              borderColor: "var(--border-subtle)",
                            }}
                          >
                            <span className="truncate">{cls.qualified_name}</span>
                            <span
                              className="shrink-0"
                              style={{ color: "var(--text-muted)" }}
                            >
                              {cls.line_count} LOC • {cls.methods.length}m
                            </span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {selectedFile.complexity.functions.length > 0 && (
                    <div>
                      <h3
                        className="mb-1.5 font-semibold"
                        style={{ color: "var(--text-primary)" }}
                      >
                        Functions & Methods (
                        {selectedFile.complexity.functions.length})
                      </h3>
                      <ul className="max-h-48 space-y-1 overflow-y-auto">
                        {selectedFile.complexity.functions.map((fn) => (
                          <li
                            key={`${fn.qualified_name}:${fn.start_line}`}
                            className="flex items-center justify-between gap-2 rounded-md border px-2.5 py-1.5 font-mono text-[11px]"
                            style={{
                              backgroundColor: "var(--surface-canvas)",
                              borderColor: "var(--border-subtle)",
                            }}
                          >
                            <span className="truncate">{fn.qualified_name}</span>
                            <span className="shrink-0">
                              <span
                                className={
                                  fn.is_complex
                                    ? "font-semibold text-red-500"
                                    : ""
                                }
                              >
                                CC:{fn.cyclomatic_complexity}
                              </span>
                              {" • "}
                              <span
                                className={
                                  fn.is_long
                                    ? "font-semibold text-amber-500"
                                    : ""
                                }
                              >
                                {fn.line_count}L
                              </span>
                            </span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              )}

              {/* Dependencies */}
              {selectedFile.dependency && (
                <div className="space-y-3">
                  <div>
                    <h3
                      className="mb-1.5 flex items-center gap-1 font-semibold"
                      style={{ color: "var(--text-primary)" }}
                    >
                      <ArrowUpRight className="h-3.5 w-3.5 text-blue-500" />
                      Internal Imports (
                      {selectedFile.dependency.internal_dependencies.length})
                    </h3>
                    {selectedFile.dependency.internal_dependencies.length === 0 ? (
                      <p style={{ color: "var(--text-muted)" }}>None</p>
                    ) : (
                      <ul className="space-y-1">
                        {selectedFile.dependency.internal_dependencies.map((dep) => (
                          <li key={dep}>
                            <button
                              type="button"
                              onClick={() => setSelectedPath(dep)}
                              className="font-mono text-[11px] text-blue-600 hover:underline dark:text-blue-400"
                            >
                              {dep}
                            </button>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>

                  <div>
                    <h3
                      className="mb-1.5 flex items-center gap-1 font-semibold"
                      style={{ color: "var(--text-primary)" }}
                    >
                      <ArrowDownLeft className="h-3.5 w-3.5 text-emerald-500" />
                      Imported By ({selectedFile.dependents.length})
                    </h3>
                    {selectedFile.dependents.length === 0 ? (
                      <p style={{ color: "var(--text-muted)" }}>None</p>
                    ) : (
                      <ul className="space-y-1">
                        {selectedFile.dependents.map((dep) => (
                          <li key={dep}>
                            <button
                              type="button"
                              onClick={() => setSelectedPath(dep)}
                              className="font-mono text-[11px] text-emerald-600 hover:underline dark:text-emerald-400"
                            >
                              {dep}
                            </button>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>

                  {selectedFile.dependency.external_libraries.length > 0 && (
                    <div>
                      <h3
                        className="mb-1.5 font-semibold"
                        style={{ color: "var(--text-primary)" }}
                      >
                        External Libraries
                      </h3>
                      <div className="flex flex-wrap gap-1">
                        {selectedFile.dependency.external_libraries.map((lib) => (
                          <SeverityBadge key={lib} variant="neutral" label={lib} />
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* Git activity */}
              {selectedFile.evolution && (
                <div>
                  <h3
                    className="mb-2 flex items-center gap-1.5 font-semibold"
                    style={{ color: "var(--text-primary)" }}
                  >
                    {selectedFile.evolution.is_hotspot && (
                      <Flame className="h-3.5 w-3.5 text-orange-500" />
                    )}
                    Git Activity
                  </h3>
                  <div
                    className="space-y-1.5 rounded-lg border p-3 font-mono text-[11px]"
                    style={{
                      backgroundColor: "var(--surface-canvas)",
                      borderColor: "var(--border-subtle)",
                    }}
                  >
                    <div className="flex justify-between">
                      <span style={{ color: "var(--text-muted)" }}>Commits</span>
                      <span>
                        {selectedFile.evolution.commit_count} (
                        {formatPercent(selectedFile.evolution.change_frequency, 0)})
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span style={{ color: "var(--text-muted)" }}>Churn</span>
                      <span>
                        <span className="text-emerald-500">
                          +{selectedFile.evolution.additions}
                        </span>
                        {" / "}
                        <span className="text-red-500">
                          -{selectedFile.evolution.deletions}
                        </span>
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span style={{ color: "var(--text-muted)" }}>Authors</span>
                      <span>{selectedFile.evolution.author_count}</span>
                    </div>
                    <div className="flex justify-between gap-2">
                      <span style={{ color: "var(--text-muted)" }}>
                        Last Modified
                      </span>
                      <span className="truncate">
                        {formatIsoDate(selectedFile.evolution.last_modified)}
                      </span>
                    </div>
                  </div>
                </div>
              )}

              {/* Debt findings */}
              {selectedFile.debt && (
                <div>
                  <h3
                    className="mb-2 font-semibold"
                    style={{ color: "var(--text-primary)" }}
                  >
                    Technical Debt Findings ({selectedFile.debt.findings.length})
                  </h3>
                  {selectedFile.debt.findings.length === 0 ? (
                    <p style={{ color: "var(--text-muted)" }}>
                      No findings recorded for this file.
                    </p>
                  ) : (
                    <ul className="space-y-2">
                      {selectedFile.debt.findings.map((finding) => (
                        <li
                          key={finding.finding_id}
                          className="rounded-lg border p-2.5"
                          style={{
                            backgroundColor: "var(--surface-canvas)",
                            borderColor: "var(--border-subtle)",
                          }}
                        >
                          <div className="flex flex-wrap items-center justify-between gap-1.5">
                            <span className="flex items-center gap-1.5">
                              <SeverityBadge variant={finding.severity} />
                              <span className="font-mono text-[11px] font-semibold">
                                {finding.category.replace(/_/g, " ")}
                              </span>
                            </span>
                            <span className="font-mono text-[11px]">
                              +{finding.points} pts
                            </span>
                          </div>
                          <p
                            className="mt-1.5 text-[11px]"
                            style={{ color: "var(--text-primary)" }}
                          >
                            {finding.message}
                          </p>
                          <p
                            className="mt-1 flex items-start gap-1 text-[11px]"
                            style={{ color: "var(--text-muted)" }}
                          >
                            <Lightbulb className="mt-0.5 h-3 w-3 shrink-0 text-blue-500" />
                            <span>{finding.recommendation}</span>
                          </p>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </div>
          </SectionCard>
        )}
      </div>
    </div>
  );
}
