import type { ReactNode } from "react";

export interface KpiCardProps {
  label: string;
  value: string | number;
  subtext?: string;
  icon?: ReactNode;
  badge?: ReactNode;
  tone?: "default" | "accent" | "success" | "warning" | "danger";
}

const TONE_ACCENT_STYLES: Record<NonNullable<KpiCardProps["tone"]>, string> = {
  default: "var(--border-subtle)",
  accent: "var(--accent-primary)",
  success: "#10b981",
  warning: "#f59e0b",
  danger: "#ef4444",
};

/**
 * Reusable metric card for dashboard overview and section headers.
 */
export function KpiCard({
  label,
  value,
  subtext,
  icon,
  badge,
  tone = "default",
}: KpiCardProps) {
  return (
    <div
      className="relative overflow-hidden rounded-xl border p-4 transition-colors"
      style={{
        backgroundColor: "var(--surface-panel)",
        borderColor: "var(--border-subtle)",
      }}
    >
      {tone !== "default" && (
        <span
          aria-hidden="true"
          className="absolute inset-x-0 top-0 h-0.5"
          style={{ backgroundColor: TONE_ACCENT_STYLES[tone] }}
        />
      )}
      <div className="flex items-start justify-between gap-2">
        <span
          className="text-xs font-medium uppercase tracking-wider"
          style={{ color: "var(--text-muted)" }}
        >
          {label}
        </span>
        {icon && (
          <span
            className="shrink-0 rounded-md p-1.5"
            style={{
              backgroundColor: "var(--surface-muted)",
              color: "var(--text-secondary)",
            }}
          >
            {icon}
          </span>
        )}
      </div>
      <div className="mt-2 flex items-baseline justify-between gap-2">
        <span
          className="font-mono text-2xl font-semibold tracking-tight"
          style={{ color: "var(--text-primary)" }}
        >
          {value}
        </span>
        {badge}
      </div>
      {subtext && (
        <p
          className="mt-1.5 truncate text-xs"
          style={{ color: "var(--text-muted)" }}
        >
          {subtext}
        </p>
      )}
    </div>
  );
}
