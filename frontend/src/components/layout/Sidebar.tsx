import {
  Activity,
  Clock,
  Dna,
  FileCode2,
  GitBranch,
  LayoutDashboard,
  Network,
  ShieldAlert,
  X,
} from "lucide-react";
import type { ComponentType } from "react";
import type { JobStatusResponse } from "../../types/api.ts";
import { formatDurationMs, formatShortPath } from "../../utils/format.ts";

export type ViewId =
  | "overview"
  | "complexity"
  | "dependencies"
  | "evolution"
  | "debt"
  | "files";

interface NavItem {
  id: ViewId;
  label: string;
  icon: ComponentType<{ className?: string }>;
}

const NAV_ITEMS: NavItem[] = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "complexity", label: "Complexity", icon: Activity },
  { id: "dependencies", label: "Dependencies", icon: Network },
  { id: "evolution", label: "Git Evolution", icon: GitBranch },
  { id: "debt", label: "Technical Debt", icon: ShieldAlert },
  { id: "files", label: "Files", icon: FileCode2 },
];

export interface SidebarProps {
  activeView: ViewId;
  onSelectView: (view: ViewId) => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  recentJobs: JobStatusResponse[];
  onLoadJob: (jobId: string) => void;
  backgroundJobsEnabled?: boolean;
}

const JOB_DOT_COLOR: Record<JobStatusResponse["status"], string> = {
  queued: "#94a3b8",
  running: "#3b82f6",
  completed: "#10b981",
  failed: "#ef4444",
};

/**
 * Responsive navigation sidebar (fixed column on desktop, slide-over drawer on mobile).
 */
export function Sidebar({
  activeView,
  onSelectView,
  mobileOpen,
  onCloseMobile,
  recentJobs,
  onLoadJob,
  backgroundJobsEnabled = true,
}: SidebarProps) {
  const sidebarContent = (
    <div className="flex h-full flex-col">
      {/* Brand header */}
      <div
        className="flex h-16 shrink-0 items-center justify-between border-b px-4"
        style={{ borderColor: "var(--border-subtle)" }}
      >
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600 text-white shadow-sm">
            <Dna className="h-4.5 w-4.5" />
          </div>
          <div className="leading-tight">
            <p
              className="text-sm font-semibold tracking-tight"
              style={{ color: "var(--text-primary)" }}
            >
              CodeDNA
            </p>
            <p
              className="text-[11px]"
              style={{ color: "var(--text-muted)" }}
            >
              Repo Intelligence
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={onCloseMobile}
          aria-label="Close navigation menu"
          className="rounded-md p-1 lg:hidden"
          style={{ color: "var(--text-secondary)" }}
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Primary navigation */}
      <nav className="flex-1 space-y-1 overflow-y-auto p-3" aria-label="Primary">
        <p
          className="px-2.5 pb-1.5 text-[10px] font-semibold uppercase tracking-widest"
          style={{ color: "var(--text-muted)" }}
        >
          Analysis
        </p>
        {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
          const isActive = activeView === id;
          return (
            <button
              key={id}
              type="button"
              onClick={() => {
                onSelectView(id);
                onCloseMobile();
              }}
              className={`flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm font-medium transition-colors ${
                isActive
                  ? "bg-blue-500/15 text-blue-600 dark:text-blue-400"
                  : "hover:bg-slate-500/10"
              }`}
              style={isActive ? undefined : { color: "var(--text-secondary)" }}
              aria-current={isActive ? "page" : undefined}
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{label}</span>
            </button>
          );
        })}

        {/* Recent background jobs */}
        {backgroundJobsEnabled && recentJobs.length > 0 && (
          <div className="pt-5">
            <p
              className="flex items-center gap-1.5 px-2.5 pb-1.5 text-[10px] font-semibold uppercase tracking-widest"
              style={{ color: "var(--text-muted)" }}
            >
              <Clock className="h-3 w-3" />
              Recent Jobs
            </p>
            <div className="space-y-1">
              {recentJobs.slice(0, 6).map((job) => {
                const canLoad = job.status === "completed";
                return (
                  <button
                    key={job.job_id}
                    type="button"
                    disabled={!canLoad}
                    onClick={() => {
                      if (canLoad) {
                        onLoadJob(job.job_id);
                        onCloseMobile();
                      }
                    }}
                    className={`flex w-full flex-col rounded-lg border px-2.5 py-2 text-left text-xs transition-colors ${
                      canLoad
                        ? "hover:bg-slate-500/10"
                        : "cursor-default opacity-75"
                    }`}
                    style={{ borderColor: "var(--border-subtle)" }}
                    title={job.repository_path}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="flex min-w-0 items-center gap-1.5">
                        <span
                          className="h-1.5 w-1.5 shrink-0 rounded-full"
                          style={{ backgroundColor: JOB_DOT_COLOR[job.status] }}
                        />
                        <span
                          className="truncate font-mono text-[11px]"
                          style={{ color: "var(--text-primary)" }}
                        >
                          {formatShortPath(job.repository_path, 22)}
                        </span>
                      </span>
                    </div>
                    <span
                      className="mt-0.5 pl-3 text-[10px] capitalize"
                      style={{ color: "var(--text-muted)" }}
                    >
                      {job.status}
                      {job.duration_ms !== null
                        ? ` • ${formatDurationMs(job.duration_ms)}`
                        : ""}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </nav>

      {/* Footer note */}
      <div
        className="shrink-0 border-t px-4 py-3 text-[11px]"
        style={{
          borderColor: "var(--border-subtle)",
          color: "var(--text-muted)",
        }}
      >
        {backgroundJobsEnabled ? "Local API mode" : "Serverless mode"} • /api/v1
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop fixed sidebar */}
      <aside
        className="hidden w-60 shrink-0 border-r lg:block"
        style={{
          backgroundColor: "var(--surface-panel)",
          borderColor: "var(--border-subtle)",
        }}
      >
        {sidebarContent}
      </aside>

      {/* Mobile slide-over drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/50 backdrop-blur-[1px]"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside
            className="relative z-10 h-full w-64 max-w-[80vw] border-r shadow-xl"
            style={{
              backgroundColor: "var(--surface-panel)",
              borderColor: "var(--border-subtle)",
            }}
          >
            {sidebarContent}
          </aside>
        </div>
      )}
    </>
  );
}
