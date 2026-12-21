import type { ReactNode } from "react";

export interface SectionCardProps {
  title: string;
  description?: string;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
  noPadding?: boolean;
}

/**
 * Consistent panel wrapper used across dashboard views.
 */
export function SectionCard({
  title,
  description,
  actions,
  children,
  className = "",
  noPadding = false,
}: SectionCardProps) {
  return (
    <section
      className={`rounded-xl border ${className}`}
      style={{
        backgroundColor: "var(--surface-panel)",
        borderColor: "var(--border-subtle)",
      }}
    >
      <header
        className="flex flex-wrap items-center justify-between gap-3 border-b px-5 py-3.5"
        style={{ borderColor: "var(--border-subtle)" }}
      >
        <div className="min-w-0">
          <h2
            className="text-sm font-semibold tracking-tight"
            style={{ color: "var(--text-primary)" }}
          >
            {title}
          </h2>
          {description && (
            <p
              className="mt-0.5 text-xs"
              style={{ color: "var(--text-muted)" }}
            >
              {description}
            </p>
          )}
        </div>
        {actions && <div className="flex items-center gap-2">{actions}</div>}
      </header>
      <div className={noPadding ? "" : "p-5"}>{children}</div>
    </section>
  );
}
