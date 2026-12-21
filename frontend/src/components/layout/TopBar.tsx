import {
  FolderGit2,
  Loader2,
  Menu,
  Moon,
  Play,
  RefreshCw,
  Square,
  Sun,
} from "lucide-react";
import type { FormEvent } from "react";
import type { BackendHealthStatus } from "../../hooks/useBackendHealth.ts";
import type { AnalysisMode } from "../../types/api.ts";

export interface TopBarProps {
  repositoryPath: string;
  onRepositoryPathChange: (value: string) => void;
  onAnalyze: () => void;
  onCancel: () => void;
  isLoading: boolean;
  mode: AnalysisMode;
  onModeChange: (mode: AnalysisMode) => void;
  backgroundJobsEnabled?: boolean;
  localPathsEnabled?: boolean;
  backendStatus: BackendHealthStatus;
  onRecheckBackend: () => void;
  theme: "dark" | "light";
  onToggleTheme: () => void;
  onOpenMobileMenu: () => void;
}

const STATUS_META: Record<
  BackendHealthStatus,
  { label: string; dot: string }
> = {
  online: { label: "API Online", dot: "#10b981" },
  checking: { label: "Checking…", dot: "#f59e0b" },
  offline: { label: "API Offline", dot: "#ef4444" },
};

/**
 * Persistent top toolbar with repository path input, execution mode toggle,
 * Analyze/Cancel action, backend health indicator, and dark/light theme switch.
 */
export function TopBar({
  repositoryPath,
  onRepositoryPathChange,
  onAnalyze,
  onCancel,
  isLoading,
  mode,
  onModeChange,
  backgroundJobsEnabled = true,
  localPathsEnabled = true,
  backendStatus,
  onRecheckBackend,
  theme,
  onToggleTheme,
  onOpenMobileMenu,
}: TopBarProps) {
  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!repositoryPath.trim() || isLoading) return;
    onAnalyze();
  };

  const healthMeta = STATUS_META[backendStatus];

  return (
    <header
      className="sticky top-0 z-30 flex min-h-16 flex-wrap items-center gap-3 border-b px-4 py-2.5 lg:px-6"
      style={{
        backgroundColor: "var(--surface-panel)",
        borderColor: "var(--border-subtle)",
      }}
    >
      {/* Mobile menu button */}
      <button
        type="button"
        onClick={onOpenMobileMenu}
        aria-label="Open navigation menu"
        className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border lg:hidden"
        style={{
          backgroundColor: "var(--surface-muted)",
          borderColor: "var(--border-subtle)",
          color: "var(--text-primary)",
        }}
      >
        <Menu className="h-4 w-4" />
      </button>

      {/* Repository path form */}
      <form
        onSubmit={handleSubmit}
        className="flex min-w-0 flex-1 items-center gap-2"
      >
        <div className="min-w-0 flex-1">
          <div className="relative">
            <FolderGit2
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2"
              style={{ color: "var(--text-muted)" }}
            />
            <input
              type="text"
              value={repositoryPath}
              onChange={(event) => onRepositoryPathChange(event.target.value)}
              placeholder={
                localPathsEnabled
                  ? "Local path or public GitHub URL (e.g. https://github.com/owner/repo)"
                  : "Public GitHub URL (e.g. https://github.com/owner/repository)"
              }
              aria-label={
                localPathsEnabled
                  ? "Local repository path or public GitHub HTTPS URL"
                  : "Public GitHub HTTPS URL"
              }
              title={
                localPathsEnabled
                  ? "Enter a local directory path or a public https://github.com/owner/repository URL"
                  : "Enter a public https://github.com/owner/repository URL (local filesystem paths are disabled in deployed serverless mode)"
              }
              className="h-9 w-full rounded-lg border pl-9 pr-3 font-mono text-xs outline-none transition-colors focus:border-blue-500 sm:text-sm"
              style={{
                backgroundColor: "var(--surface-canvas)",
                borderColor: "var(--border-subtle)",
                color: "var(--text-primary)",
              }}
            />
          </div>
          <p
            className="mt-1 hidden truncate text-[10px] sm:block"
            style={{ color: "var(--text-muted)" }}
          >
            {localPathsEnabled
              ? "Supports local directories and public HTTPS GitHub repositories (full clone, temporary cleanup after analysis)."
              : "Deployed serverless mode: public HTTPS GitHub repositories only (synchronous analysis, temporary archive cleanup)."}
          </p>
        </div>

        {/* Mode toggle: Background Job (default) vs Sync */}
        <div
          className="hidden shrink-0 items-center rounded-lg border p-0.5 sm:flex"
          style={{
            backgroundColor: "var(--surface-canvas)",
            borderColor: "var(--border-subtle)",
          }}
          role="group"
          aria-label="Execution mode"
        >
          <button
            type="button"
            disabled={!backgroundJobsEnabled}
            onClick={() => onModeChange("job")}
            title={
              backgroundJobsEnabled
                ? "Run analysis as a background job with stage polling"
                : "Background jobs are disabled in serverless mode"
            }
            className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${
              mode === "job"
                ? "bg-blue-600 text-white"
                : "hover:opacity-100 opacity-75"
            }`}
            style={mode === "job" ? undefined : { color: "var(--text-secondary)" }}
          >
            Job
          </button>
          <button
            type="button"
            onClick={() => onModeChange("sync")}
            className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
              mode === "sync"
                ? "bg-blue-600 text-white"
                : "hover:opacity-100 opacity-75"
            }`}
            style={mode === "sync" ? undefined : { color: "var(--text-secondary)" }}
          >
            Sync
          </button>
        </div>

        {isLoading ? (
          <button
            type="button"
            onClick={onCancel}
            className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-lg border border-red-500/40 bg-red-500/15 px-3.5 text-xs font-semibold text-red-600 transition-opacity hover:opacity-90 dark:text-red-400"
          >
            <Square className="h-3.5 w-3.5 fill-current" />
            <span>Cancel</span>
          </button>
        ) : (
          <button
            type="submit"
            disabled={!repositoryPath.trim()}
            className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 text-xs font-semibold text-white transition-colors hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5 fill-current" />
            <span>Analyze</span>
          </button>
        )}
      </form>

      {/* Right-side status & theme controls */}
      <div className="flex shrink-0 items-center gap-2">
        <button
          type="button"
          onClick={onRecheckBackend}
          title="Click to recheck backend API health"
          className="inline-flex h-9 items-center gap-2 rounded-lg border px-2.5 text-xs font-medium transition-opacity hover:opacity-90"
          style={{
            backgroundColor: "var(--surface-canvas)",
            borderColor: "var(--border-subtle)",
            color: "var(--text-secondary)",
          }}
        >
          {backendStatus === "checking" ? (
            <Loader2 className="h-3 w-3 animate-spin" />
          ) : (
            <span
              className="h-2 w-2 rounded-full"
              style={{ backgroundColor: healthMeta.dot }}
            />
          )}
          <span className="hidden md:inline">{healthMeta.label}</span>
          {backendStatus === "offline" && <RefreshCw className="h-3 w-3" />}
        </button>

        <button
          type="button"
          onClick={onToggleTheme}
          aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
          title={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
          className="inline-flex h-9 w-9 items-center justify-center rounded-lg border transition-opacity hover:opacity-90"
          style={{
            backgroundColor: "var(--surface-canvas)",
            borderColor: "var(--border-subtle)",
            color: "var(--text-primary)",
          }}
        >
          {theme === "dark" ? (
            <Sun className="h-4 w-4" />
          ) : (
            <Moon className="h-4 w-4" />
          )}
        </button>
      </div>
    </header>
  );
}
