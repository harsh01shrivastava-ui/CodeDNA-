import { MarkerType, type Edge, type Node } from "@xyflow/react";
import type { DependencyEdge, DependencyNode } from "../types/api.ts";

/**
 * Custom payload stored on every React Flow dependency node.
 * Defined as a `type` alias (not `interface`) so it satisfies `@xyflow/react`'s
 * `Record<string, unknown>` constraint in strict TypeScript.
 */
export type DependencyNodeData = {
  id: string;
  fileName: string;
  directory: string;
  module: string;
  inDegree: number;
  outDegree: number;
  totalDegree: number;
  isInCycle: boolean;
  isSelectedCycle: boolean;
  isHighlyConnected: boolean;
  isSelected: boolean;
  isDimmed: boolean;
};

export type DependencyFlowNode = Node<DependencyNodeData, "dependency">;

export interface CycleMembership {
  cycleNodeIds: Set<string>;
  cycleEdgeKeys: Set<string>;
}

export interface BuildGraphOptions {
  nodes: DependencyNode[];
  edges: DependencyEdge[];
  cycles: string[][];
  highConnectivityThreshold: number;
  searchQuery: string;
  hideIsolated: boolean;
  cyclesOnly: boolean;
  selectedCycleIndex: number | null;
  selectedNodeId: string | null;
}

export interface BuildGraphResult {
  nodes: DependencyFlowNode[];
  edges: Edge[];
  cycleNodeIds: Set<string>;
  cycleEdgeKeys: Set<string>;
}

const NODE_WIDTH = 228;
const COLUMN_GAP = 92;
const ROW_GAP = 108;

export function makeEdgeKey(source: string, target: string): string {
  return `${source}->${target}`;
}

/**
 * Build sets of node IDs and directed edge keys that belong to a list of cycles.
 */
export function computeCycleMembership(cycles: string[][]): CycleMembership {
  const cycleNodeIds = new Set<string>();
  const cycleEdgeKeys = new Set<string>();

  for (const cycle of cycles) {
    if (cycle.length === 0) continue;
    for (let i = 0; i < cycle.length; i += 1) {
      const source = cycle[i];
      const target = cycle[(i + 1) % cycle.length];
      cycleNodeIds.add(source);
      cycleEdgeKeys.add(makeEdgeKey(source, target));
    }
  }

  return { cycleNodeIds, cycleEdgeKeys };
}

function splitFilePath(filePath: string): { fileName: string; directory: string } {
  const lastSlash = filePath.lastIndexOf("/");
  if (lastSlash === -1) {
    return { fileName: filePath, directory: "." };
  }
  return {
    fileName: filePath.slice(lastSlash + 1),
    directory: filePath.slice(0, lastSlash),
  };
}

/**
 * Assign deterministic layered (column, row) coordinates using a longest-path
 * DAG-friendly ranking that tolerates circular edges safely.
 */
function computeLayeredPositions(
  nodes: DependencyNode[],
  edges: DependencyEdge[],
): Map<string, { x: number; y: number }> {
  const nodeIds = new Set(nodes.map((n) => n.id));
  const outgoing = new Map<string, string[]>();
  const incomingCount = new Map<string, number>();

  for (const node of nodes) {
    outgoing.set(node.id, []);
    incomingCount.set(node.id, 0);
  }

  for (const edge of edges) {
    if (!nodeIds.has(edge.source) || !nodeIds.has(edge.target)) continue;
    if (edge.source === edge.target) continue;
    outgoing.get(edge.source)!.push(edge.target);
    incomingCount.set(edge.target, (incomingCount.get(edge.target) ?? 0) + 1);
  }

  // Kahn's topological pass gives clean left-to-right layers for acyclic graphs.
  const layer = new Map<string, number>();
  const remainingIn = new Map(incomingCount);
  const queue = nodes
    .filter((node) => (remainingIn.get(node.id) ?? 0) === 0)
    .map((node) => node.id)
    .sort((a, b) => a.localeCompare(b));

  for (const id of queue) {
    layer.set(id, 0);
  }

  const visited = new Set<string>();
  while (queue.length > 0) {
    const current = queue.shift()!;
    visited.add(current);
    const currentLayer = layer.get(current) ?? 0;

    for (const next of outgoing.get(current) ?? []) {
      const candidateLayer = currentLayer + 1;
      if (candidateLayer > (layer.get(next) ?? 0)) {
        layer.set(next, candidateLayer);
      }
      const nextIn = (remainingIn.get(next) ?? 1) - 1;
      remainingIn.set(next, nextIn);
      if (nextIn === 0) {
        queue.push(next);
      }
    }
  }

  // Nodes participating in cycles were never popped; place them stably after roots.
  const unvisited = nodes
    .filter((node) => !visited.has(node.id))
    .sort((a, b) => b.total_degree - a.total_degree || a.id.localeCompare(b.id));

  for (const node of unvisited) {
    if (!layer.has(node.id)) {
      layer.set(node.id, Math.max(0, Math.min(2, layer.size % 3)));
    }
  }

  // Group nodes by layer and sort deterministically within each column.
  const columns = new Map<number, DependencyNode[]>();
  for (const node of nodes) {
    const col = layer.get(node.id) ?? 0;
    const list = columns.get(col) ?? [];
    list.push(node);
    columns.set(col, list);
  }

  const positions = new Map<string, { x: number; y: number }>();
  const sortedCols = Array.from(columns.keys()).sort((a, b) => a - b);

  // Determine the tallest column so shorter columns are vertically centered.
  const maxRows = Math.max(
    1,
    ...sortedCols.map((col) => (columns.get(col) ?? []).length),
  );

  for (let colIdx = 0; colIdx < sortedCols.length; colIdx += 1) {
    const colKey = sortedCols[colIdx];
    const items = (columns.get(colKey) ?? []).sort(
      (a, b) => b.total_degree - a.total_degree || a.id.localeCompare(b.id),
    );
    const verticalOffset = ((maxRows - items.length) * ROW_GAP) / 2;

    for (let rowIdx = 0; rowIdx < items.length; rowIdx += 1) {
      positions.set(items[rowIdx].id, {
        x: colIdx * (NODE_WIDTH + COLUMN_GAP),
        y: verticalOffset + rowIdx * ROW_GAP,
      });
    }
  }

  return positions;
}

/**
 * Filter, lay out, and style React Flow nodes and edges from a DependencyReport.
 */
export function buildDependencyFlowGraph(
  options: BuildGraphOptions,
): BuildGraphResult {
  const {
    nodes,
    edges,
    cycles,
    highConnectivityThreshold,
    searchQuery,
    hideIsolated,
    cyclesOnly,
    selectedCycleIndex,
    selectedNodeId,
  } = options;

  const { cycleNodeIds, cycleEdgeKeys } = computeCycleMembership(cycles);
  const selectedCycle =
    selectedCycleIndex !== null && cycles[selectedCycleIndex]
      ? [cycles[selectedCycleIndex]]
      : [];
  const selectedCycleMembership = computeCycleMembership(selectedCycle);

  // Determine visible node set based on toggles.
  let visibleNodes = nodes;
  if (cyclesOnly) {
    visibleNodes = visibleNodes.filter((node) => cycleNodeIds.has(node.id));
  } else if (hideIsolated) {
    visibleNodes = visibleNodes.filter((node) => node.total_degree > 0);
  }

  const normalizedQuery = searchQuery.trim().toLowerCase();
  if (normalizedQuery) {
    visibleNodes = visibleNodes.filter(
      (node) =>
        node.id.toLowerCase().includes(normalizedQuery) ||
        node.module.toLowerCase().includes(normalizedQuery),
    );
  }

  const visibleNodeIds = new Set(visibleNodes.map((node) => node.id));
  const visibleEdges = edges.filter(
    (edge) => visibleNodeIds.has(edge.source) && visibleNodeIds.has(edge.target),
  );

  // Neighbors of the selected node for clear focus highlighting.
  const selectedNeighbors = new Set<string>();
  if (selectedNodeId && visibleNodeIds.has(selectedNodeId)) {
    selectedNeighbors.add(selectedNodeId);
    for (const edge of visibleEdges) {
      if (edge.source === selectedNodeId) selectedNeighbors.add(edge.target);
      if (edge.target === selectedNodeId) selectedNeighbors.add(edge.source);
    }
  }

  const hasCycleFocus = selectedCycleMembership.cycleNodeIds.size > 0;
  const hasNodeFocus = selectedNodeId !== null && visibleNodeIds.has(selectedNodeId);

  const positions = computeLayeredPositions(visibleNodes, visibleEdges);

  const flowNodes: DependencyFlowNode[] = visibleNodes.map((node) => {
    const { fileName, directory } = splitFilePath(node.id);
    const isInCycle = cycleNodeIds.has(node.id);
    const isSelectedCycle = selectedCycleMembership.cycleNodeIds.has(node.id);
    const isSelected = selectedNodeId === node.id;

    let isDimmed = false;
    if (hasCycleFocus && !isSelectedCycle) {
      isDimmed = true;
    } else if (!hasCycleFocus && hasNodeFocus && !selectedNeighbors.has(node.id)) {
      isDimmed = true;
    }

    return {
      id: node.id,
      type: "dependency",
      position: positions.get(node.id) ?? { x: 0, y: 0 },
      data: {
        id: node.id,
        fileName,
        directory,
        module: node.module,
        inDegree: node.in_degree,
        outDegree: node.out_degree,
        totalDegree: node.total_degree,
        isInCycle,
        isSelectedCycle,
        isHighlyConnected: node.total_degree >= highConnectivityThreshold,
        isSelected,
        isDimmed,
      },
    };
  });

  const flowEdges: Edge[] = visibleEdges.map((edge) => {
    const key = makeEdgeKey(edge.source, edge.target);
    const isInCycle = cycleEdgeKeys.has(key);
    const isSelectedCycleEdge = selectedCycleMembership.cycleEdgeKeys.has(key);
    const isConnectedToSelected =
      hasNodeFocus &&
      (edge.source === selectedNodeId || edge.target === selectedNodeId);

    let stroke = "#64748b";
    let strokeWidth = 1.5;
    let opacity = 0.72;
    let animated = false;

    if (isSelectedCycleEdge) {
      stroke = "#ef4444";
      strokeWidth = 2.8;
      opacity = 1;
      animated = true;
    } else if (isInCycle) {
      stroke = "#f97316";
      strokeWidth = 2.2;
      opacity = hasCycleFocus ? 0.25 : 0.95;
      animated = !hasCycleFocus;
    } else if (hasCycleFocus) {
      opacity = 0.14;
    } else if (hasNodeFocus) {
      if (isConnectedToSelected) {
        stroke = "#3b82f6";
        strokeWidth = 2.2;
        opacity = 1;
      } else {
        opacity = 0.16;
      }
    }

    return {
      id: key,
      source: edge.source,
      target: edge.target,
      animated,
      style: {
        stroke,
        strokeWidth,
        opacity,
      },
      markerEnd: {
        type: MarkerType.ArrowClosed,
        width: 16,
        height: 16,
        color: stroke,
      },
      ariaLabel: `${edge.source} imports ${edge.target}`,
    };
  });

  return {
    nodes: flowNodes,
    edges: flowEdges,
    cycleNodeIds,
    cycleEdgeKeys,
  };
}
