import {
  Background,
  Controls,
  MiniMap,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
} from "@xyflow/react";
import {
  AlertTriangle,
  ArrowDownLeft,
  ArrowUpRight,
  Eye,
  EyeOff,
  GitFork,
  Map as MapIcon,
  Maximize2,
  Network,
  Package,
  RefreshCw,
  Search,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { DataTable, type DataTableColumn } from "../components/common/DataTable.tsx";
import { EmptyState } from "../components/common/EmptyState.tsx";
import { KpiCard } from "../components/common/KpiCard.tsx";
import { SectionCard } from "../components/common/SectionCard.tsx";
import { SeverityBadge } from "../components/common/SeverityBadge.tsx";
import { DependencyNodeCard } from "../components/graph/DependencyNodeCard.tsx";
import type {
  DependencyEdge,
  DependencyReport,
  FileDependencyResult,
  ModuleConnectivity,
  UnresolvedImportRecord,
} from "../types/api.ts";
import { formatNumber, formatShortPath } from "../utils/format.ts";
import {
  buildDependencyFlowGraph,
  type DependencyFlowNode,
} from "../utils/graphLayout.ts";

// Defined at module scope so React Flow never remounts custom nodes between renders.
const NODE_TYPES = {
  dependency: DependencyNodeCard,
};

export interface DependenciesViewProps {
  dependencies: DependencyReport | null;
  theme: "dark" | "light";
}

interface GraphCanvasProps {
  dependencies: DependencyReport;
  theme: "dark" | "light";
}

function DependencyGraphWorkspace({ dependencies, theme }: GraphCanvasProps) {
  const { fitView } = useReactFlow();

  const [searchQuery, setSearchQuery] = useState("");
  const [hideIsolated, setHideIsolated] = useState(false);
  const [cyclesOnly, setCyclesOnly] = useState(false);
  const [showMinimap, setShowMinimap] = useState(true);
  const [selectedCycleIndex, setSelectedCycleIndex] = useState<number | null>(
    null,
  );
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);

  const { nodes, edges, cycleNodeIds } = useMemo(
    () =>
      buildDependencyFlowGraph({
        nodes: dependencies.graph.nodes,
        edges: dependencies.graph.edges,
        cycles: dependencies.circular_dependencies,
        highConnectivityThreshold: dependencies.high_connectivity_threshold,
        searchQuery,
        hideIsolated,
        cyclesOnly,
        selectedCycleIndex,
        selectedNodeId,
      }),
    [
      dependencies,
      searchQuery,
      hideIsolated,
      cyclesOnly,
      selectedCycleIndex,
      selectedNodeId,
    ],
  );

  // Re-fit view smoothly when the user selects a specific circular dependency cycle.
  useEffect(() => {
    if (selectedCycleIndex === null) return;
    const cycle = dependencies.circular_dependencies[selectedCycleIndex];
    if (!cycle || cycle.length === 0) return;

    const timer = window.setTimeout(() => {
      void fitView({
        nodes: cycle.map((id) => ({ id })),
        padding: 0.35,
        duration: 350,
      });
    }, 60);
    return () => window.clearTimeout(timer);
  }, [selectedCycleIndex, dependencies.circular_dependencies, fitView]);

  const handleFitAll = useCallback(() => {
    void fitView({ padding: 0.2, duration: 300 });
  }, [fitView]);

  const handleClearSelection = useCallback(() => {
    setSelectedCycleIndex(null);
    setSelectedNodeId(null);
  }, []);

  const handleSelectCycle = (index: number) => {
    setSelectedNodeId(null);
    setSelectedCycleIndex((prev) => (prev === index ? null : index));
  };

  const handleNodeClick = useCallback((_event: unknown, node: DependencyFlowNode) => {
    setSelectedCycleIndex(null);
    setSelectedNodeId((prev) => (prev === node.id ? null : node.id));
  }, []);

  const selectedNodeInfo = useMemo(() => {
    if (!selectedNodeId) return null;
    const node = dependencies.graph.nodes.find((n) => n.id === selectedNodeId);
    if (!node) return null;

    const outgoing: DependencyEdge[] = dependencies.graph.edges.filter(
      (edge) => edge.source === selectedNodeId,
    );
    const incoming: DependencyEdge[] = dependencies.graph.edges.filter(
      (edge) => edge.target === selectedNodeId,
    );
    const fileDetail: FileDependencyResult | undefined = dependencies.files?.find(
      (f) => f.file_path === selectedNodeId,
    );
    const memberCycles = dependencies.circular_dependencies
      .map((cycle, idx) => ({ cycle, idx }))
      .filter(({ cycle }) => cycle.includes(selectedNodeId));

    return { node, outgoing, incoming, fileDetail, memberCycles };
  }, [dependencies, selectedNodeId]);

  const hasCycles = dependencies.circular_dependencies.length > 0;
  const hasAnySelection = selectedCycleIndex !== null || selectedNodeId !== null;

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-[1fr_340px]">
      {/* Main React Flow canvas card */}
      <SectionCard
        title="Directed Dependency Graph"
        description={`${nodes.length} visible node${nodes.length === 1 ? "" : "s"} • ${edges.length} visible edge${edges.length === 1 ? "" : "s"}`}
        noPadding
        actions={
          <div className="flex flex-wrap items-center gap-1.5">
            {hasAnySelection && (
              <button
                type="button"
                onClick={handleClearSelection}
                className="inline-flex items-center gap-1 rounded-md border px-2 py-1 text-[11px] font-medium hover:opacity-90"
                style={{
                  backgroundColor: "var(--surface-muted)",
                  borderColor: "var(--border-subtle)",
                  color: "var(--text-primary)",
                }}
              >
                <X className="h-3 w-3" />
                Clear Focus
              </button>
            )}
            <button
              type="button"
              onClick={handleFitAll}
              className="inline-flex items-center gap-1 rounded-md border px-2 py-1 text-[11px] font-medium hover:opacity-90"
              style={{
                backgroundColor: "var(--surface-canvas)",
                borderColor: "var(--border-subtle)",
                color: "var(--text-secondary)",
              }}
              title="Fit visible graph to viewport"
            >
              <Maximize2 className="h-3 w-3" />
              Fit View
            </button>
          </div>
        }
      >
        {/* Filter & control toolbar */}
        <div
          className="flex flex-wrap items-center gap-2 border-b px-4 py-2.5"
          style={{ borderColor: "var(--border-subtle)" }}
        >
          <div className="relative min-w-[180px] flex-1 max-w-xs">
            <Search
              className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2"
              style={{ color: "var(--text-muted)" }}
            />
            <input
              type="search"
              value={searchQuery}
              onChange={(event) => setSearchQuery(event.target.value)}
              placeholder="Search node or module…"
              aria-label="Filter dependency nodes"
              className="w-full rounded-lg border py-1.5 pl-8 pr-3 text-xs outline-none transition-colors focus:border-blue-500"
              style={{
                backgroundColor: "var(--surface-canvas)",
                borderColor: "var(--border-subtle)",
                color: "var(--text-primary)",
              }}
            />
          </div>

          <button
            type="button"
            onClick={() => setHideIsolated((v) => !v)}
            disabled={cyclesOnly}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition-colors disabled:opacity-40 ${
              hideIsolated ? "bg-blue-600 text-white border-blue-600" : ""
            }`}
            style={
              hideIsolated
                ? undefined
                : {
                    backgroundColor: "var(--surface-canvas)",
                    borderColor: "var(--border-subtle)",
                    color: "var(--text-secondary)",
                  }
            }
          >
            {hideIsolated ? (
              <EyeOff className="h-3.5 w-3.5" />
            ) : (
              <Eye className="h-3.5 w-3.5" />
            )}
            Hide Isolated
          </button>

          <button
            type="button"
            onClick={() => {
              setCyclesOnly((prev) => {
                const next = !prev;
                if (!next) setSelectedCycleIndex(null);
                return next;
              });
            }}
            disabled={!hasCycles}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition-colors disabled:opacity-40 ${
              cyclesOnly ? "bg-red-600 text-white border-red-600" : ""
            }`}
            style={
              cyclesOnly
                ? undefined
                : {
                    backgroundColor: "var(--surface-canvas)",
                    borderColor: "var(--border-subtle)",
                    color: "var(--text-secondary)",
                  }
            }
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Cycles Only ({dependencies.circular_dependencies.length})
          </button>

          <button
            type="button"
            onClick={() => setShowMinimap((v) => !v)}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition-colors ${
              showMinimap ? "bg-slate-600 text-white border-slate-600" : ""
            }`}
            style={
              showMinimap
                ? undefined
                : {
                    backgroundColor: "var(--surface-canvas)",
                    borderColor: "var(--border-subtle)",
                    color: "var(--text-secondary)",
                  }
            }
          >
            <MapIcon className="h-3.5 w-3.5" />
            Minimap
          </button>
        </div>

        {/* Graph canvas */}
        <div className="relative h-[540px] w-full">
          {nodes.length === 0 ? (
            <div className="flex h-full flex-col items-center justify-center p-6 text-center">
              <Network
                className="mb-3 h-8 w-8"
                style={{ color: "var(--text-muted)" }}
              />
              <p
                className="text-sm font-medium"
                style={{ color: "var(--text-primary)" }}
              >
                No matching nodes to display
              </p>
              <p
                className="mt-1 text-xs"
                style={{ color: "var(--text-muted)" }}
              >
                Try clearing the search query or disabling active graph filters.
              </p>
            </div>
          ) : (
            <ReactFlow
              nodes={nodes}
              edges={edges}
              nodeTypes={NODE_TYPES}
              colorMode={theme}
              fitView
              fitViewOptions={{ padding: 0.2 }}
              minZoom={0.2}
              maxZoom={2}
              onlyRenderVisibleElements
              onNodeClick={handleNodeClick}
              onPaneClick={handleClearSelection}
              proOptions={{ hideAttribution: true }}
            >
              <Background gap={20} size={1} />
              <Controls showInteractive={false} />
              {showMinimap && (
                <MiniMap
                  pannable
                  zoomable
                  nodeColor={(node) => {
                    if (cycleNodeIds.has(node.id)) return "#ef4444";
                    if (node.id === selectedNodeId) return "#3b82f6";
                    return "#64748b";
                  }}
                />
              )}
            </ReactFlow>
          )}
        </div>

        {/* Legend bar */}
        <div
          className="flex flex-wrap items-center gap-4 border-t px-4 py-2 text-[11px]"
          style={{
            borderColor: "var(--border-subtle)",
            color: "var(--text-muted)",
          }}
        >
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-blue-500" />
            Standard module
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-violet-500" />
            Highly connected (deg ≥ {dependencies.high_connectivity_threshold})
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-orange-500" />
            In circular dependency
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-red-500" />
            Selected cycle
          </span>
        </div>
      </SectionCard>

      {/* Right-hand side panel: Node Inspector or Circular Dependencies list */}
      <div className="space-y-4">
        {selectedNodeInfo ? (
          <SectionCard
            title="Node Inspector"
            description={selectedNodeInfo.node.module || "(root)"}
            actions={
              <button
                type="button"
                onClick={() => setSelectedNodeId(null)}
                aria-label="Close node inspector"
                className="rounded-md p-1 opacity-75 hover:opacity-100"
                style={{ color: "var(--text-secondary)" }}
              >
                <X className="h-4 w-4" />
              </button>
            }
          >
            <div className="space-y-4 text-xs">
              <div>
                <p
                  className="font-mono font-semibold break-all"
                  style={{ color: "var(--text-primary)" }}
                >
                  {selectedNodeInfo.node.id}
                </p>
                <div className="mt-2 grid grid-cols-3 gap-2">
                  {[
                    { label: "In", value: selectedNodeInfo.node.in_degree },
                    { label: "Out", value: selectedNodeInfo.node.out_degree },
                    { label: "Total", value: selectedNodeInfo.node.total_degree },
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
                        className="font-mono text-sm font-semibold"
                        style={{ color: "var(--text-primary)" }}
                      >
                        {stat.value}
                      </p>
                    </div>
                  ))}
                </div>
              </div>

              {selectedNodeInfo.memberCycles.length > 0 && (
                <div>
                  <p className="mb-1.5 font-semibold text-red-500 dark:text-red-400">
                    Cycle Membership ({selectedNodeInfo.memberCycles.length})
                  </p>
                  <div className="space-y-1.5">
                    {selectedNodeInfo.memberCycles.map(({ idx, cycle }) => (
                      <button
                        key={idx}
                        type="button"
                        onClick={() => handleSelectCycle(idx)}
                        className="w-full rounded-lg border border-red-500/30 bg-red-500/10 p-2 text-left font-mono text-[11px] transition-opacity hover:opacity-90"
                        style={{ color: "var(--text-primary)" }}
                      >
                        Cycle #{idx + 1} ({cycle.length} files)
                      </button>
                    ))}
                  </div>
                </div>
              )}

              <div>
                <p
                  className="mb-1.5 flex items-center gap-1 font-semibold"
                  style={{ color: "var(--text-primary)" }}
                >
                  <ArrowUpRight className="h-3.5 w-3.5 text-blue-500" />
                  Imports ({selectedNodeInfo.outgoing.length})
                </p>
                {selectedNodeInfo.outgoing.length === 0 ? (
                  <p style={{ color: "var(--text-muted)" }}>
                    No internal file imports.
                  </p>
                ) : (
                  <ul className="max-h-40 space-y-1.5 overflow-y-auto">
                    {selectedNodeInfo.outgoing.map((edge) => (
                      <li
                        key={edge.target}
                        className="rounded-md border p-2"
                        style={{
                          backgroundColor: "var(--surface-canvas)",
                          borderColor: "var(--border-subtle)",
                        }}
                      >
                        <button
                          type="button"
                          onClick={() => setSelectedNodeId(edge.target)}
                          className="font-mono font-medium text-blue-600 hover:underline dark:text-blue-400"
                        >
                          {formatShortPath(edge.target, 32)}
                        </button>
                        {edge.lines.length > 0 && (
                          <p
                            className="mt-0.5 font-mono text-[10px]"
                            style={{ color: "var(--text-muted)" }}
                          >
                            lines: {edge.lines.join(", ")}
                          </p>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div>
                <p
                  className="mb-1.5 flex items-center gap-1 font-semibold"
                  style={{ color: "var(--text-primary)" }}
                >
                  <ArrowDownLeft className="h-3.5 w-3.5 text-emerald-500" />
                  Imported By ({selectedNodeInfo.incoming.length})
                </p>
                {selectedNodeInfo.incoming.length === 0 ? (
                  <p style={{ color: "var(--text-muted)" }}>
                    No internal modules import this file.
                  </p>
                ) : (
                  <ul className="max-h-40 space-y-1.5 overflow-y-auto">
                    {selectedNodeInfo.incoming.map((edge) => (
                      <li
                        key={edge.source}
                        className="rounded-md border p-2"
                        style={{
                          backgroundColor: "var(--surface-canvas)",
                          borderColor: "var(--border-subtle)",
                        }}
                      >
                        <button
                          type="button"
                          onClick={() => setSelectedNodeId(edge.source)}
                          className="font-mono font-medium text-emerald-600 hover:underline dark:text-emerald-400"
                        >
                          {formatShortPath(edge.source, 32)}
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              {selectedNodeInfo.fileDetail && (
                <>
                  {selectedNodeInfo.fileDetail.external_libraries.length > 0 && (
                    <div>
                      <p
                        className="mb-1.5 font-semibold"
                        style={{ color: "var(--text-primary)" }}
                      >
                        External Libraries
                      </p>
                      <div className="flex flex-wrap gap-1">
                        {selectedNodeInfo.fileDetail.external_libraries.map((lib) => (
                          <SeverityBadge key={lib} variant="neutral" label={lib} />
                        ))}
                      </div>
                    </div>
                  )}

                  {selectedNodeInfo.fileDetail.error && (
                    <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-2.5">
                      <p className="font-semibold text-amber-600 dark:text-amber-400">
                        {selectedNodeInfo.fileDetail.error.type}
                      </p>
                      <p
                        className="mt-0.5"
                        style={{ color: "var(--text-secondary)" }}
                      >
                        {selectedNodeInfo.fileDetail.error.message}
                      </p>
                    </div>
                  )}
                </>
              )}
            </div>
          </SectionCard>
        ) : (
          <SectionCard
            title="Circular Dependencies"
            description="Click any cycle to highlight its nodes and edges"
            actions={
              <SeverityBadge
                variant={hasCycles ? "critical" : "success"}
                label={hasCycles ? `${dependencies.circular_dependencies.length} found` : "None"}
              />
            }
          >
            {!hasCycles ? (
              <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                No circular dependencies detected in the internal import graph.
                Click any node on the graph to inspect its imports and dependents.
              </p>
            ) : (
              <ul className="max-h-[460px] space-y-2 overflow-y-auto">
                {dependencies.circular_dependencies.map((cycle, index) => {
                  const isSelected = selectedCycleIndex === index;
                  return (
                    <li key={`${index}-${cycle.join("|")}`}>
                      <button
                        type="button"
                        onClick={() => handleSelectCycle(index)}
                        className={`w-full rounded-lg border p-3 text-left transition-colors ${
                          isSelected
                            ? "border-red-500 bg-red-500/15"
                            : "hover:border-red-500/50 hover:bg-red-500/5"
                        }`}
                        style={
                          isSelected
                            ? undefined
                            : {
                                backgroundColor: "var(--surface-canvas)",
                                borderColor: "var(--border-subtle)",
                              }
                        }
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span
                            className="text-xs font-semibold"
                            style={{ color: "var(--text-primary)" }}
                          >
                            Cycle #{index + 1}
                          </span>
                          <SeverityBadge
                            variant="critical"
                            label={`${cycle.length} nodes`}
                          />
                        </div>
                        <p
                          className="mt-1.5 font-mono text-[11px] leading-relaxed break-all"
                          style={{ color: "var(--text-secondary)" }}
                        >
                          {cycle.map((f) => formatShortPath(f, 24)).join(" → ")} →{" "}
                          {formatShortPath(cycle[0], 24)}
                        </p>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </SectionCard>
        )}
      </div>
    </div>
  );
}

/**
 * Full Dependency Graph view powered by `@xyflow/react` and live DependencyReport data.
 */
export function DependenciesView({
  dependencies,
  theme,
}: DependenciesViewProps) {
  const highConnColumns: DataTableColumn<ModuleConnectivity>[] = useMemo(
    () => [
      {
        key: "file_path",
        header: "File / Module",
        sortValue: (row) => row.file_path,
        render: (row) => (
          <div>
            <p className="font-mono font-medium">{row.file_path}</p>
            <p
              className="font-mono text-[11px]"
              style={{ color: "var(--text-muted)" }}
            >
              {row.module || "(root)"}
            </p>
          </div>
        ),
      },
      {
        key: "in_degree",
        header: "In",
        align: "right",
        sortValue: (row) => row.in_degree,
        render: (row) => <span className="font-mono">{row.in_degree}</span>,
      },
      {
        key: "out_degree",
        header: "Out",
        align: "right",
        sortValue: (row) => row.out_degree,
        render: (row) => <span className="font-mono">{row.out_degree}</span>,
      },
      {
        key: "total_degree",
        header: "Total",
        align: "right",
        sortValue: (row) => row.total_degree,
        render: (row) => (
          <span className="font-mono font-semibold text-violet-500">
            {row.total_degree}
          </span>
        ),
      },
    ],
    [],
  );

  const unresolvedColumns: DataTableColumn<UnresolvedImportRecord>[] = useMemo(
    () => [
      {
        key: "file_path",
        header: "Source File",
        sortValue: (row) => row.file_path,
        render: (row) => (
          <span className="font-mono">
            {row.file_path}:{row.line}
          </span>
        ),
      },
      {
        key: "module",
        header: "Import Target",
        sortValue: (row) => row.module,
        render: (row) => (
          <span className="font-mono font-medium text-amber-600 dark:text-amber-400">
            {".".repeat(row.level)}
            {row.module}
            {row.imported_name ? `.${row.imported_name}` : ""}
          </span>
        ),
      },
      {
        key: "statement_type",
        header: "Type",
        sortValue: (row) => row.statement_type,
        render: (row) => (
          <SeverityBadge
            variant="warning"
            label={row.is_relative ? "relative" : row.statement_type}
          />
        ),
      },
    ],
    [],
  );

  if (!dependencies) {
    return (
      <EmptyState
        title="Dependency data not available"
        description="The Dependency Mapper module was not included in this analysis run."
        icon={<Network className="h-6 w-6" />}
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
          Dependency Graph
        </h1>
        <p className="mt-0.5 text-xs" style={{ color: "var(--text-muted)" }}>
          Interactive directed import graph • High connectivity threshold: ≥{" "}
          {dependencies.high_connectivity_threshold}
        </p>
      </div>

      {/* KPI cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Graph Nodes"
          value={formatNumber(dependencies.graph.node_count)}
          subtext={`${formatNumber(dependencies.analyzed_files)} analyzed • ${formatNumber(dependencies.error_files)} error`}
          icon={<Network className="h-4 w-4" />}
        />
        <KpiCard
          label="Internal Edges"
          value={formatNumber(dependencies.graph.edge_count)}
          subtext={`${formatNumber(dependencies.highly_connected_modules.length)} highly connected`}
          icon={<GitFork className="h-4 w-4" />}
        />
        <KpiCard
          label="Circular Cycles"
          value={formatNumber(dependencies.circular_dependencies.length)}
          icon={<RefreshCw className="h-4 w-4" />}
          tone={
            dependencies.circular_dependencies.length > 0 ? "danger" : "success"
          }
        />
        <KpiCard
          label="External / Unresolved"
          value={`${formatNumber(dependencies.third_party_libraries.length)} / ${formatNumber(dependencies.unresolved_imports.length)}`}
          subtext={`${formatNumber(dependencies.standard_libraries.length)} stdlib modules`}
          icon={
            dependencies.unresolved_imports.length > 0 ? (
              <AlertTriangle className="h-4 w-4" />
            ) : (
              <Package className="h-4 w-4" />
            )
          }
          tone={dependencies.unresolved_imports.length > 0 ? "warning" : "default"}
        />
      </div>

      {/* Interactive React Flow workspace */}
      <ReactFlowProvider>
        <DependencyGraphWorkspace dependencies={dependencies} theme={theme} />
      </ReactFlowProvider>

      {/* External Libraries */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <SectionCard
          title="Third-Party Libraries"
          description={`${dependencies.third_party_libraries.length} non-stdlib external package(s)`}
        >
          {dependencies.third_party_libraries.length === 0 ? (
            <p className="text-xs" style={{ color: "var(--text-muted)" }}>
              No third-party libraries detected.
            </p>
          ) : (
            <div className="flex flex-wrap gap-1.5">
              {dependencies.third_party_libraries.map((lib) => (
                <SeverityBadge key={lib} variant="info" label={lib} />
              ))}
            </div>
          )}
        </SectionCard>

        <SectionCard
          title="Standard Libraries"
          description={`${dependencies.standard_libraries.length} Python standard library module(s)`}
        >
          {dependencies.standard_libraries.length === 0 ? (
            <p className="text-xs" style={{ color: "var(--text-muted)" }}>
              No standard library imports detected.
            </p>
          ) : (
            <div className="flex flex-wrap gap-1.5">
              {dependencies.standard_libraries.map((lib) => (
                <SeverityBadge key={lib} variant="neutral" label={lib} />
              ))}
            </div>
          )}
        </SectionCard>
      </div>

      {/* Highly Connected Modules & Unresolved Imports */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <SectionCard
          title="Highly Connected Modules"
          description={`Modules with total degree ≥ ${dependencies.high_connectivity_threshold}`}
          noPadding
        >
          <DataTable
            rows={dependencies.highly_connected_modules}
            columns={highConnColumns}
            getRowKey={(row) => row.file_path}
            pageSize={8}
            initialSortKey="total_degree"
            initialSortDirection="desc"
            emptyMessage="No modules exceed the high connectivity threshold."
          />
        </SectionCard>

        <SectionCard
          title="Unresolved Imports"
          description="Relative imports escaping root or missing internal modules"
          noPadding
        >
          <DataTable
            rows={dependencies.unresolved_imports}
            columns={unresolvedColumns}
            getRowKey={(row, idx) => `${row.file_path}-${row.line}-${idx}`}
            pageSize={8}
            searchPlaceholder="Filter unresolved imports…"
            searchFilter={(row, q) =>
              row.file_path.toLowerCase().includes(q) ||
              row.module.toLowerCase().includes(q)
            }
            emptyMessage="No unresolved imports detected."
          />
        </SectionCard>
      </div>
    </div>
  );
}
