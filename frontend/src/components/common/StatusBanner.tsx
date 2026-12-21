import { AlertTriangle, CheckCircle2, Info, X } from "lucide-react";
import type { PartialIssue } from "../../hooks/useAnalysis.ts";

export interface StatusBannerProps {
  tone?: "warning" | "info" | "success";
  title: string;
  items?: PartialIssue[];
  message?: string;
  onDismiss?: () => void;
}

const TONE_CLASSES: Record<
  NonNullable<StatusBannerProps["tone"]>,
  { wrapper: string; icon: string }
> = {
  warning: {
    wrapper:
      "border-amber-500/30 bg-amber-500/10 text-amber-900 dark:text-amber-200",
    icon: "text-amber-600 dark:text-amber-400",
  },
  info: {
    wrapper:
      "border-blue-500/30 bg-blue-500/10 text-blue-900 dark:text-blue-200",
    icon: "text-blue-600 dark:text-blue-400",
  },
  success: {
    wrapper:
      "border-emerald-500/30 bg-emerald-500/10 text-emerald-900 dark:text-emerald-200",
    icon: "text-emerald-600 dark:text-emerald-400",
  },
};

/**
 * Non-blocking banner for partial module warnings (e.g. syntax errors or missing Git history).
 */
export function StatusBanner({
  tone = "warning",
  title,
  items,
  message,
  onDismiss,
}: StatusBannerProps) {
  const styles = TONE_CLASSES[tone];
  const Icon =
    tone === "success"
      ? CheckCircle2
      : tone === "info"
        ? Info
        : AlertTriangle;

  return (
    <div
      role="status"
      className={`flex items-start gap-3 rounded-xl border px-4 py-3 text-sm ${styles.wrapper}`}
    >
      <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${styles.icon}`} />
      <div className="min-w-0 flex-1">
        <p className="font-medium">{title}</p>
        {message && <p className="mt-0.5 text-xs opacity-90">{message}</p>}
        {items && items.length > 0 && (
          <ul className="mt-1.5 space-y-1 text-xs opacity-90">
            {items.map((item, idx) => (
              <li key={`${item.module}-${idx}`}>
                <span className="font-mono font-semibold uppercase">
                  {item.module}:
                </span>{" "}
                {item.message}
              </li>
            ))}
          </ul>
        )}
      </div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss banner"
          className="rounded-md p-1 opacity-70 transition-opacity hover:opacity-100"
        >
          <X className="h-4 w-4" />
        </button>
      )}
    </div>
  );
}
