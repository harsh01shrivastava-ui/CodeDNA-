import type { DebtSeverity } from "../../types/api.ts";

export type BadgeVariant =
  | DebtSeverity
  | "info"
  | "success"
  | "warning"
  | "neutral";

export interface SeverityBadgeProps {
  label?: string;
  variant: BadgeVariant;
}

const VARIANT_CLASSES: Record<BadgeVariant, string> = {
  critical:
    "bg-red-500/15 text-red-600 border-red-500/30 dark:text-red-400 dark:border-red-500/30",
  high: "bg-orange-500/15 text-orange-700 border-orange-500/30 dark:text-orange-400 dark:border-orange-500/30",
  medium:
    "bg-amber-500/15 text-amber-700 border-amber-500/30 dark:text-amber-300 dark:border-amber-500/30",
  low: "bg-sky-500/15 text-sky-700 border-sky-500/30 dark:text-sky-300 dark:border-sky-500/30",
  info: "bg-blue-500/15 text-blue-700 border-blue-500/30 dark:text-blue-300 dark:border-blue-500/30",
  success:
    "bg-emerald-500/15 text-emerald-700 border-emerald-500/30 dark:text-emerald-300 dark:border-emerald-500/30",
  warning:
    "bg-amber-500/15 text-amber-700 border-amber-500/30 dark:text-amber-300 dark:border-amber-500/30",
  neutral:
    "bg-slate-500/15 text-slate-700 border-slate-500/25 dark:text-slate-300 dark:border-slate-500/30",
};

/**
 * Compact badge for debt severities, statuses, and flags.
 */
export function SeverityBadge({ label, variant }: SeverityBadgeProps) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium capitalize leading-4 whitespace-nowrap ${VARIANT_CLASSES[variant]}`}
    >
      {label ?? variant}
    </span>
  );
}
