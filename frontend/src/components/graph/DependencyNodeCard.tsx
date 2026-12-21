import { memo } from "react";
import { Handle, Position, type NodeProps } from "@xyflow/react";
import type { DependencyFlowNode } from "../../utils/graphLayout.ts";

/**
 * Custom React Flow node card showing file name, folder, degree metrics,
 * and visual accents for cycle membership or high connectivity.
 * Wrapped in React.memo to avoid unnecessary re-renders on pan/zoom/selection.
 */
function DependencyNodeCardComponent({
  data,
}: NodeProps<DependencyFlowNode>) {
  let borderColor = "var(--border-subtle)";
  let accentColor = "var(--accent-primary)";
  let shadowClass = "shadow-sm";

  if (data.isSelectedCycle) {
    borderColor = "#ef4444";
    accentColor = "#ef4444";
    shadowClass = "shadow-[0_0_0_2px_rgba(239,68,68,0.35)]";
  } else if (data.isInCycle) {
    borderColor = "#f97316";
    accentColor = "#f97316";
  } else if (data.isSelected) {
    borderColor = "#3b82f6";
    accentColor = "#3b82f6";
    shadowClass = "shadow-[0_0_0_2px_rgba(59,130,246,0.3)]";
  } else if (data.isHighlyConnected) {
    borderColor = "#8b5cf6";
    accentColor = "#8b5cf6";
  }

  return (
    <div
      className={`relative w-[228px] overflow-hidden rounded-lg border px-3 py-2 transition-opacity ${shadowClass}`}
      style={{
        backgroundColor: "var(--surface-panel)",
        borderColor,
        opacity: data.isDimmed ? 0.3 : 1,
      }}
      title={data.id}
    >
      <span
        aria-hidden="true"
        className="absolute inset-y-0 left-0 w-1"
        style={{ backgroundColor: accentColor }}
      />

      <Handle
        type="target"
        position={Position.Left}
        className="!h-2 !w-2 !border-0"
        style={{ backgroundColor: accentColor }}
      />

      <div className="pl-1.5">
        <div className="flex items-center justify-between gap-2">
          <p
            className="truncate font-mono text-xs font-semibold"
            style={{ color: "var(--text-primary)" }}
          >
            {data.fileName}
          </p>
          {data.isInCycle && (
            <span className="shrink-0 rounded bg-red-500/15 px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wide text-red-500 dark:text-red-400">
              Cycle
            </span>
          )}
        </div>
        <p
          className="mt-0.5 truncate font-mono text-[10px]"
          style={{ color: "var(--text-muted)" }}
        >
          {data.directory}
        </p>

        <div
          className="mt-2 flex items-center gap-2 border-t pt-1.5 font-mono text-[10px]"
          style={{
            borderColor: "var(--border-subtle)",
            color: "var(--text-secondary)",
          }}
        >
          <span>in:{data.inDegree}</span>
          <span>out:{data.outDegree}</span>
          <span
            className="ml-auto font-semibold"
            style={{
              color: data.isHighlyConnected
                ? "#8b5cf6"
                : "var(--text-secondary)",
            }}
          >
            deg:{data.totalDegree}
          </span>
        </div>
      </div>

      <Handle
        type="source"
        position={Position.Right}
        className="!h-2 !w-2 !border-0"
        style={{ backgroundColor: accentColor }}
      />
    </div>
  );
}

export const DependencyNodeCard = memo(DependencyNodeCardComponent);
