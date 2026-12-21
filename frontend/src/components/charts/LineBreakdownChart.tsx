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
import type { LineMetrics } from "../../types/api.ts";
import { formatNumber, formatPercent } from "../../utils/format.ts";

export interface LineBreakdownChartProps {
  lineMetrics: LineMetrics | null | undefined;
}

/**
 * Horizontal bar chart displaying code, comment, and blank line counts.
 */
export function LineBreakdownChart({ lineMetrics }: LineBreakdownChartProps) {
  if (!lineMetrics || lineMetrics.total_lines === 0) {
    return (
      <div
        className="flex h-60 items-center justify-center text-sm"
        style={{ color: "var(--text-muted)" }}
      >
        No line metrics available.
      </div>
    );
  }

  const { total_lines, code_lines, comment_lines, blank_lines } = lineMetrics;
  const data = [
    { name: "Code", count: code_lines, color: "#3b82f6" },
    { name: "Comments", count: comment_lines, color: "#10b981" },
    { name: "Blank", count: blank_lines, color: "#64748b" },
  ];

  return (
    <div className="space-y-4">
      <div className="h-44 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={data}
            layout="vertical"
            margin={{ top: 4, right: 20, left: 10, bottom: 4 }}
          >
            <CartesianGrid
              stroke="var(--border-subtle)"
              strokeDasharray="3 3"
              horizontal={false}
            />
            <XAxis
              type="number"
              tick={{ fill: "var(--text-muted)", fontSize: 11 }}
              axisLine={{ stroke: "var(--border-subtle)" }}
              tickLine={{ stroke: "var(--border-subtle)" }}
            />
            <YAxis
              type="category"
              dataKey="name"
              width={72}
              tick={{ fill: "var(--text-secondary)", fontSize: 12 }}
              axisLine={false}
              tickLine={false}
            />
            <Tooltip
              cursor={{ fill: "rgba(148, 163, 184, 0.1)" }}
              formatter={(value: number) => [
                `${formatNumber(value)} lines (${formatPercent(value / total_lines)})`,
                "Lines",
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
            <Bar dataKey="count" radius={[0, 6, 6, 0]} barSize={24}>
              {data.map((entry) => (
                <Cell key={entry.name} fill={entry.color} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div
        className="flex flex-wrap items-center justify-between gap-2 border-t pt-3 text-xs"
        style={{
          borderColor: "var(--border-subtle)",
          color: "var(--text-muted)",
        }}
      >
        <span>
          Total lines:{" "}
          <strong
            className="font-mono"
            style={{ color: "var(--text-primary)" }}
          >
            {formatNumber(total_lines)}
          </strong>
        </span>
        <span>
          Code ratio:{" "}
          <strong
            className="font-mono"
            style={{ color: "var(--text-primary)" }}
          >
            {formatPercent(code_lines / total_lines)}
          </strong>
        </span>
      </div>
    </div>
  );
}
