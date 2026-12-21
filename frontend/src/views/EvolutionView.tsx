import {
  Activity,
  ChevronDown,
  ChevronRight,
  Flame,
  GitBranch,
  GitCommitHorizontal,
  Minus,
  Plus,
} from "lucide-react";
import { useMemo, useState } from "react";
import { ContributorChart } from "../components/charts/ContributorChart.tsx";
import { EvolutionTimelineChart } from "../components/charts/EvolutionTimelineChart.tsx";
import { DataTable, type DataTableColumn } from "../components/common/DataTable.tsx";
import { EmptyState } from "../components/common/EmptyState.tsx";
import { KpiCard } from "../components/common/KpiCard.tsx";
import { SectionCard } from "../components/common/SectionCard.tsx";
import { SeverityBadge } from "../components/common/SeverityBadge.tsx";
import { StatusBanner } from "../components/common/StatusBanner.tsx";
import type {
  CommitInfo,
  FileEvolutionMetrics,
  GitEvolutionReport,
} from "../types/api.ts";
import {
  formatIsoDate,
  formatNumber,
  formatPercent,
  formatShortPath,
} from "../utils/format.ts";

export interface EvolutionViewProps {
  evolution: GitEvolutionReport | null;
}

/**
 * Git Evolution view showing commit KPIs, daily timeline, contributor activity,
 * hotspots, recent commits, and known analysis limitations.
 */
export function EvolutionView({ evolution }: EvolutionViewProps) {
  const [hotspotsOnly, setHotspotsOnly] = useState(false);
  const [showLimitations, setShowLimitations] = useState(false);

  const fileColumns: DataTableColumn<FileEvolutionMetrics>[] = useMemo(
    () => [
      {
        key: "file_path",
        header: "File",
        sortValue: (row) => row.file_path,
        render: (row) => (
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono font-medium" title={row.file_path}>
              {formatShortPath(row.file_path, 48)}
            </span>
            {row.is_hotspot && <SeverityBadge variant="critical" label="Hotspot" />}
          </div>
        ),
      },
      {
        key: "commit_count",
        header: "Commits",
        align: "right",
        sortValue: (row) => row.commit_count,
        render: (row) => (
          <span className="font-mono font-semibold">
            {formatNumber(row.commit_count)}
          </span>
        ),
      },
      {
        key: "change_frequency",
        header: "Frequency",
        align: "right",
        sortValue: (row) => row.change_frequency,
        render: (row) => (
          <span className="font-mono">{formatPercent(row.change_frequency, 0)}</span>
        ),
      },
      {
        key: "total_churn",
        header: "Churn (+/-)",
        align: "right",
        sortValue: (row) => row.total_churn,
        render: (row) => (
          <span className="font-mono text-[11px]">
            <span className="text-emerald-600 dark:text-emerald-400">
              +{formatNumber(row.additions)}
            </span>
            {" / "}
            <span className="text-red-500 dark:text-red-400">
              -{formatNumber(row.deletions)}
            </span>
          </span>
        ),
      },
      {
        key: "author_count",
        header: "Authors",
        align: "right",
        sortValue: (row) => row.author_count,
        render: (row) => <span className="font-mono">{row.author_count}</span>,
      },
    ],
    [],
  );

  const commitColumns: DataTableColumn<CommitInfo>[] = useMemo(
    () => [
      {
        key: "short_hash",
        header: "Hash",
        sortValue: (row) => row.short_hash,
        render: (row) => (
          <span className="font-mono text-[11px] text-blue-600 dark:text-blue-400">
            {row.short_hash}
          </span>
        ),
      },
      {
        key: "summary",
        header: "Message",
        sortValue: (row) => row.summary,
        render: (row) => (
          <div className="min-w-0 max-w-md">
            <div className="flex items-center gap-1.5">
              <span className="truncate font-medium">{row.summary}</span>
              {row.is_merge && <SeverityBadge variant="neutral" label="merge" />}
            </div>
            <p
              className="mt-0.5 text-[11px]"
              style={{ color: "var(--text-muted)" }}
            >
              {row.author_name} • {formatIsoDate(row.timestamp)}
            </p>
          </div>
        ),
      },
      {
        key: "files_changed",
        header: "Files",
        align: "right",
        sortValue: (row) => row.files_changed,
        render: (row) => <span className="font-mono">{row.files_changed}</span>,
      },
      {
        key: "total_changes",
        header: "Changes",
        align: "right",
        sortValue: (row) => row.total_changes,
        render: (row) => (
          <span className="font-mono text-[11px]">
            <span className="text-emerald-600 dark:text-emerald-400">
              +{formatNumber(row.additions)}
            </span>
            {" / "}
            <span className="text-red-500 dark:text-red-400">
              -{formatNumber(row.deletions)}
            </span>
          </span>
        ),
      },
    ],
    [],
  );

  if (!evolution) {
    return (
      <EmptyState
        title="Git evolution data not available"
        description="The Git Evolution Analyzer module was not included in this analysis run."
        icon={<GitBranch className="h-6 w-6" />}
      />
    );
  }

  const displayedFiles = hotspotsOnly
    ? evolution.hotspots
    : evolution.file_metrics.length > 0
      ? evolution.file_metrics
      : evolution.most_modified_files;

  const recentCommits = [...evolution.commits].reverse();

  return (
    <div className="space-y-6">
      <div>
        <h1
          className="text-xl font-semibold tracking-tight"
          style={{ color: "var(--text-primary)" }}
        >
          Git Evolution
        </h1>
        <p className="mt-0.5 text-xs" style={{ color: "var(--text-muted)" }}>
          Revision: <span className="font-mono">{evolution.rev}</span> • Hotspot
          threshold: ≥ {evolution.hotspot_settings.min_commits} commits and ≥{" "}
          {formatPercent(evolution.hotspot_settings.frequency_threshold, 0)}{" "}
          frequency
          {evolution.hotspot_settings.statistical_threshold !== null
            ? ` (or > ${evolution.hotspot_settings.statistical_threshold} statistical outlier)`
            : ""}
        </p>
      </div>

      {evolution.status !== "ok" ? (
        <div className="space-y-4">
          <StatusBanner
            tone="warning"
            title={`Git history unavailable (${evolution.status.replace(/_/g, " ")})`}
            message={
              evolution.error?.message ??
              "This directory does not contain readable Git commit history."
            }
          />
          <EmptyState
            title="No commit history to visualize"
            description="Initialize a Git repository and make at least one commit to inspect evolution timelines, contributors, and code hotspots."
            icon={<GitBranch className="h-6 w-6" />}
          />
        </div>
      ) : (
        <>
          {/* KPI grid */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
            <KpiCard
              label="Total Commits"
              value={formatNumber(evolution.total_commits)}
              subtext={`${formatNumber(evolution.total_files_seen)} files seen`}
              icon={<GitCommitHorizontal className="h-4 w-4" />}
              tone="accent"
            />
            <KpiCard
              label="Additions"
              value={`+${formatNumber(evolution.total_additions)}`}
              icon={<Plus className="h-4 w-4 text-emerald-500" />}
              tone="success"
            />
            <KpiCard
              label="Deletions"
              value={`-${formatNumber(evolution.total_deletions)}`}
              icon={<Minus className="h-4 w-4 text-red-500" />}
              tone="danger"
            />
            <KpiCard
              label="Total Churn"
              value={formatNumber(evolution.total_churn)}
              subtext={`${formatNumber(evolution.contributors.length)} contributor${evolution.contributors.length === 1 ? "" : "s"}`}
              icon={<Activity className="h-4 w-4" />}
            />
            <KpiCard
              label="Hotspots"
              value={formatNumber(evolution.hotspots.length)}
              icon={<Flame className="h-4 w-4 text-orange-500" />}
              tone={evolution.hotspots.length > 0 ? "warning" : "success"}
            />
          </div>

          {/* Charts */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <SectionCard
              title="Evolution Timeline"
              description="Daily UTC additions, deletions, and commit activity"
              className="lg:col-span-2"
            >
              <EvolutionTimelineChart timeline={evolution.timeline} />
            </SectionCard>

            <SectionCard
              title="Contributor Activity"
              description="Top contributors ranked by commit count"
            >
              <ContributorChart contributors={evolution.contributors} />
            </SectionCard>
          </div>

          {/* Most modified files & hotspots */}
          <SectionCard
            title="Most Modified Files & Hotspots"
            description="Files ranked by commit frequency and total churn"
            noPadding
          >
            <DataTable
              rows={displayedFiles}
              columns={fileColumns}
              getRowKey={(row) => row.file_path}
              initialSortKey="commit_count"
              initialSortDirection="desc"
              pageSize={10}
              searchPlaceholder="Search file path…"
              searchFilter={(row, q) =>
                row.file_path.toLowerCase().includes(q)
              }
              emptyMessage={
                hotspotsOnly
                  ? "No files met the hotspot criteria."
                  : "No file evolution records found."
              }
              toolbarExtra={
                <div
                  className="flex items-center rounded-lg border p-0.5"
                  style={{
                    backgroundColor: "var(--surface-canvas)",
                    borderColor: "var(--border-subtle)",
                  }}
                >
                  <button
                    type="button"
                    onClick={() => setHotspotsOnly(false)}
                    className={`rounded-md px-2 py-1 text-[11px] font-medium ${
                      !hotspotsOnly ? "bg-blue-600 text-white" : "opacity-80"
                    }`}
                  >
                    All ({evolution.file_metrics.length})
                  </button>
                  <button
                    type="button"
                    onClick={() => setHotspotsOnly(true)}
                    className={`rounded-md px-2 py-1 text-[11px] font-medium ${
                      hotspotsOnly ? "bg-red-600 text-white" : "opacity-80"
                    }`}
                  >
                    Hotspots ({evolution.hotspots.length})
                  </button>
                </div>
              }
            />
          </SectionCard>

          {/* Recent commits */}
          <SectionCard
            title="Recent Commits"
            description={`${recentCommits.length} commit(s) ordered newest first`}
            noPadding
          >
            <DataTable
              rows={recentCommits}
              columns={commitColumns}
              getRowKey={(row) => row.commit_hash}
              pageSize={10}
              searchPlaceholder="Search commit message or author…"
              searchFilter={(row, q) =>
                row.summary.toLowerCase().includes(q) ||
                row.author_name.toLowerCase().includes(q) ||
                row.short_hash.toLowerCase().includes(q)
              }
              emptyMessage="No commits match your search."
            />
          </SectionCard>
        </>
      )}

      {/* Known limitations */}
      {evolution.limitations.length > 0 && (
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
            <span>Known Git Analysis Limitations ({evolution.limitations.length})</span>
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
              {evolution.limitations.map((item, idx) => (
                <li key={idx}>{item}</li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
