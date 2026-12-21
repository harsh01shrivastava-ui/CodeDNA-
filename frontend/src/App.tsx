import { Suspense, lazy, useEffect, useState } from "react";
import { Loader2, Terminal } from "lucide-react";
import { EmptyState } from "./components/common/EmptyState.tsx";
import { ErrorState } from "./components/common/ErrorState.tsx";
import { LoadingState } from "./components/common/LoadingState.tsx";
import { SeverityBadge } from "./components/common/SeverityBadge.tsx";
import { StatusBanner } from "./components/common/StatusBanner.tsx";
import { Sidebar, type ViewId } from "./components/layout/Sidebar.tsx";
import { TopBar } from "./components/layout/TopBar.tsx";
import { useAnalysis } from "./hooks/useAnalysis.ts";
import { useBackendHealth } from "./hooks/useBackendHealth.ts";

// Lazy-load dashboard views so initial page load stays fast and modular.
const OverviewView = lazy(() =>
  import("./views/OverviewView.tsx").then((m) => ({ default: m.OverviewView })),
);
const ComplexityView = lazy(() =>
  import("./views/ComplexityView.tsx").then((m) => ({
    default: m.ComplexityView,
  })),
);
const DependenciesView = lazy(() =>
  import("./views/DependenciesView.tsx").then((m) => ({
    default: m.DependenciesView,
  })),
);
const EvolutionView = lazy(() =>
  import("./views/EvolutionView.tsx").then((m) => ({
    default: m.EvolutionView,
  })),
);
const DebtView = lazy(() =>
  import("./views/DebtView.tsx").then((m) => ({ default: m.DebtView })),
);
const FilesView = lazy(() =>
  import("./views/FilesView.tsx").then((m) => ({ default: m.FilesView })),
);

function ViewFallback() {
  return (
    <div
      className="flex min-h-64 items-center justify-center rounded-xl border text-sm"
      style={{
        backgroundColor: "var(--surface-panel)",
        borderColor: "var(--border-subtle)",
        color: "var(--text-muted)",
      }}
    >
      <Loader2 className="mr-2 h-4 w-4 animate-spin" />
      Loading view…
    </div>
  );
}

/**
 * CodeDNA application shell connecting all six lazy-loaded dashboard views
 * to the FastAPI backend via Stage 2 hooks.
 */
export default function App() {
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [activeView, setActiveView] = useState<ViewId>("overview");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [repositoryPath, setRepositoryPath] = useState("");
  const [showWarnings, setShowWarnings] = useState(true);

  const backend = useBackendHealth();
  const backgroundJobsEnabled =
    backend.health?.features?.background_jobs === true;
  const localPathsEnabled = backend.health?.features?.local_paths ?? true;
  const analysis = useAnalysis({ backgroundJobsEnabled });

  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark");
  }, [theme]);

  const handleAnalyze = () => {
    const trimmed = repositoryPath.trim();
    if (!trimmed) return;
    setShowWarnings(true);
    void analysis.runAnalysis({
      repository_path: trimmed,
      include_file_details: true,
    });
  };

  return (
    <div
      className="flex min-h-screen"
      style={{
        backgroundColor: "var(--surface-canvas)",
        color: "var(--text-primary)",
      }}
    >
      <Sidebar
        activeView={activeView}
        onSelectView={setActiveView}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
        recentJobs={analysis.recentJobs}
        onLoadJob={(jobId) => {
          setShowWarnings(true);
          void analysis.loadJobResult(jobId);
        }}
        backgroundJobsEnabled={backgroundJobsEnabled}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar
          repositoryPath={repositoryPath}
          onRepositoryPathChange={setRepositoryPath}
          onAnalyze={handleAnalyze}
          onCancel={analysis.cancel}
          isLoading={analysis.isLoading}
          mode={analysis.mode}
          onModeChange={analysis.setMode}
          backgroundJobsEnabled={backgroundJobsEnabled}
          localPathsEnabled={localPathsEnabled}
          backendStatus={backend.status}
          onRecheckBackend={backend.recheck}
          theme={theme}
          onToggleTheme={() =>
            setTheme((current) => (current === "dark" ? "light" : "dark"))
          }
          onOpenMobileMenu={() => setMobileMenuOpen(true)}
        />

        <main className="mx-auto flex w-full max-w-7xl flex-1 flex-col gap-5 p-4 lg:p-6">
          {/* Mobile execution mode toggle */}
          <div className="flex items-center justify-between gap-2 sm:hidden">
            <span
              className="text-xs font-medium"
              style={{ color: "var(--text-muted)" }}
            >
              Execution Mode
            </span>
            <div
              className="flex items-center rounded-lg border p-0.5"
              style={{
                backgroundColor: "var(--surface-panel)",
                borderColor: "var(--border-subtle)",
              }}
            >
              <button
                type="button"
                disabled={!backgroundJobsEnabled}
                onClick={() => analysis.setMode("job")}
                className={`rounded-md px-2.5 py-1 text-xs font-medium disabled:cursor-not-allowed disabled:opacity-40 ${
                  analysis.mode === "job" ? "bg-blue-600 text-white" : ""
                }`}
              >
                Job
              </button>
              <button
                type="button"
                onClick={() => analysis.setMode("sync")}
                className={`rounded-md px-2.5 py-1 text-xs font-medium ${
                  analysis.mode === "sync" ? "bg-blue-600 text-white" : ""
                }`}
              >
                Sync
              </button>
            </div>
          </div>

          {analysis.error && (
            <ErrorState
              error={analysis.error}
              onRetry={repositoryPath.trim() ? handleAnalyze : undefined}
              onDismiss={analysis.clearError}
            />
          )}

          {analysis.isLoading && (
            <LoadingState
              activeJob={analysis.mode === "job" ? analysis.activeJob : null}
              onCancel={analysis.cancel}
            />
          )}

          {!analysis.isLoading && !analysis.result && (
            <EmptyState
              title="Ready to analyze a repository"
              description={
                localPathsEnabled
                  ? "Enter a local repository path or a public GitHub HTTPS URL (e.g. https://github.com/owner/repo) above and click Analyze. Background job mode streams live cloning and analysis stages."
                  : "Enter a public GitHub HTTPS URL (e.g. https://github.com/owner/repo) above and click Analyze. Deployed serverless mode runs synchronous analysis directly against the GitHub archive and REST API."
              }
              icon={<Terminal className="h-6 w-6" />}
              action={
                <div className="flex flex-wrap items-center justify-center gap-2">
                  <SeverityBadge
                    variant={
                      backend.status === "online"
                        ? "success"
                        : backend.status === "offline"
                          ? "critical"
                          : "warning"
                    }
                    label={
                      backend.status === "online"
                        ? "Backend Connected"
                        : backend.status === "offline"
                          ? "Backend Offline"
                          : "Checking Backend"
                    }
                  />
                  <SeverityBadge
                    variant="info"
                    label={
                      analysis.mode === "job"
                        ? "Background Job Mode"
                        : "Synchronous Mode"
                    }
                  />
                </div>
              }
            />
          )}

          {!analysis.isLoading && analysis.result && (
            <>
              {showWarnings && analysis.partialIssues.length > 0 && (
                <StatusBanner
                  tone="warning"
                  title="Analysis completed with partial warnings"
                  items={analysis.partialIssues}
                  onDismiss={() => setShowWarnings(false)}
                />
              )}

              <Suspense fallback={<ViewFallback />}>
                {activeView === "overview" && (
                  <OverviewView
                    data={analysis.result}
                    onNavigate={setActiveView}
                  />
                )}
                {activeView === "complexity" && (
                  <ComplexityView complexity={analysis.result.complexity} />
                )}
                {activeView === "dependencies" && (
                  <DependenciesView
                    dependencies={analysis.result.dependencies}
                    theme={theme}
                  />
                )}
                {activeView === "evolution" && (
                  <EvolutionView evolution={analysis.result.evolution} />
                )}
                {activeView === "debt" && (
                  <DebtView debt={analysis.result.debt} />
                )}
                {activeView === "files" && <FilesView data={analysis.result} />}
              </Suspense>
            </>
          )}
        </main>
      </div>
    </div>
  );
}
