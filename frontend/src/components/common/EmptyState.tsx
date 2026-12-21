import { FolderSearch } from "lucide-react";
import type { ReactNode } from "react";

export interface EmptyStateProps {
  title: string;
  description: string;
  icon?: ReactNode;
  action?: ReactNode;
}

/**
 * Friendly empty state for initial landing screen and filtered zero-result views.
 */
export function EmptyState({
  title,
  description,
  icon,
  action,
}: EmptyStateProps) {
  return (
    <div
      className="flex flex-col items-center justify-center rounded-xl border border-dashed px-6 py-14 text-center"
      style={{
        backgroundColor: "var(--surface-panel)",
        borderColor: "var(--border-subtle)",
      }}
    >
      <div
        className="mb-4 flex h-12 w-12 items-center justify-center rounded-xl border"
        style={{
          backgroundColor: "var(--surface-muted)",
          borderColor: "var(--border-subtle)",
          color: "var(--text-secondary)",
        }}
      >
        {icon ?? <FolderSearch className="h-6 w-6" />}
      </div>
      <h3
        className="text-base font-semibold tracking-tight"
        style={{ color: "var(--text-primary)" }}
      >
        {title}
      </h3>
      <p
        className="mt-1.5 max-w-md text-sm"
        style={{ color: "var(--text-muted)" }}
      >
        {description}
      </p>
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}
