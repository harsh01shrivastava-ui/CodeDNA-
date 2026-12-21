import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { formatNumber } from "../../utils/format.ts";

const SEVERITY_COLORS: Record<string, string> = {
  critical: "#ef4444",
  high: "#f97316",
  medium: "#f59e0b",
  low: "#38bdf8",
};

const CATEGORY_COLOR = "#3b82f6";

export interface DebtBreakdownChartProps {
  mode: "severity" | "category";
  dataMap: Record<string, number>;
  unitLabel: "findings" | "points";
}

function formatCategoryLabel(raw: string): string {
  return raw.replace(/_/g, " ").replace(/\b\w/g, (ch) => ch.toUpperCase());
}

/**
 * Bar chart visualizing technical debt breakdown by severity or category.
 */
export function DebtBreakdownChart({
  mode,
  dataMap,
  unitLabel,
}: DebtBreakdownChartProps) {
  const orderedSeverityKeys = ["critical", "high", "medium", "low"];

  const entries =
    mode === "severity"
      ? orderedSeverityKeys.map((key) => ({
          key,
          label: key.charAt(0).toUpperCase() + key.slice(1),
          value: dataMap[key] ?? 0,
          color: SEVERITY_COLORS[key] ?? "#64748b",
        }))
      : Object.entries(dataMap)
          .filter(([, value]) => value > 0)
          .sort((a, b) => b[1] - a[1])
          .map(([key, value]) => ({
            key,
            label: formatCategoryLabel(key),
            value,
            color: CATEGORY_COLOR,
          }));

  const total = entries.reduce((sum, item) => sum + item.value, 0);
  if (total === 0) {
    return (
      <div
        className="flex h-56 items-center justify-center text-sm"
        style={{ color: "var(--text-muted)" }}
      >
        No {unitLabel} recorded.
      </div>
    );
  }

  return (
    <div className="h-56 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={entries}
          layout="vertical"
          margin={{ top: 4, right: 20, left: 8, bottom: 4 }}
        >
          <CartesianGrid
            stroke="var(--border-subtle)"
            strokeDasharray="3 3"
            horizontal={false}
          />
          <XAxis
            type="number"
            allowDecimals={false}
            tick={{ fill: "var(--text-muted)", fontSize: 11 }}
            axisLine={{ stroke: "var(--border-subtle)" }}
            tickLine={{ stroke: "var(--border-subtle)" }}
          />
          <YAxis
            type="category"
            dataKey="label"
            width={mode === "category" ? 132 : 70}
            tick={{ fill: "var(--text-secondary)", fontSize: 11 }}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip
            cursor={{ fill: "rgba(148, 163, 184, 0.1)" }}
            formatter={(value: number) => [
              `${formatNumber(value)} ${unitLabel}`,
              mode === "severity" ? "Severity" : "Category",
            ]}
            contentStyle={{
              backgroundColor: "var(--surface-panel)",
              borderColor: "var(--border-subtle)",
              borderRadius: "8px",
              color: "var(--text-primary)",
              fontSize: "12px",
            }}
            itemStyle={{ color: "var(--text-primary)" }}
          />
          <Bar dataKey="value" radius={[0, 6, 6, 0]} barSize={20}>
            {entries.map((entry) => (
              <Cell key={entry.key} fill={entry.color} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
