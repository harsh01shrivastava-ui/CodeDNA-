import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { TimelineEntry } from "../../types/api.ts";
import { formatNumber } from "../../utils/format.ts";

export interface EvolutionTimelineChartProps {
  timeline: TimelineEntry[];
}

/**
 * Combined daily timeline chart showing code additions/deletions (bars)
 * alongside daily commit counts (line).
 */
export function EvolutionTimelineChart({
  timeline,
}: EvolutionTimelineChartProps) {
  if (timeline.length === 0) {
    return (
      <div
        className="flex h-64 items-center justify-center text-sm"
        style={{ color: "var(--text-muted)" }}
      >
        No commit timeline data available.
      </div>
    );
  }

  return (
    <div className="h-72 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart
          data={timeline}
          margin={{ top: 8, right: 16, left: 0, bottom: 8 }}
        >
          <CartesianGrid
            stroke="var(--border-subtle)"
            strokeDasharray="3 3"
            vertical={false}
          />
          <XAxis
            dataKey="date"
            tick={{ fill: "var(--text-muted)", fontSize: 11 }}
            axisLine={{ stroke: "var(--border-subtle)" }}
            tickLine={false}
          />
          <YAxis
            yAxisId="churn"
            tick={{ fill: "var(--text-muted)", fontSize: 11 }}
            axisLine={{ stroke: "var(--border-subtle)" }}
            tickLine={{ stroke: "var(--border-subtle)" }}
          />
          <YAxis
            yAxisId="commits"
            orientation="right"
            allowDecimals={false}
            tick={{ fill: "var(--text-muted)", fontSize: 11 }}
            axisLine={{ stroke: "var(--border-subtle)" }}
            tickLine={false}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: "var(--surface-panel)",
              borderColor: "var(--border-subtle)",
              borderRadius: "8px",
              color: "var(--text-primary)",
              fontSize: "12px",
            }}
            itemStyle={{ color: "var(--text-primary)" }}
            formatter={(value: number, name: string) => [
              formatNumber(value),
              name,
            ]}
          />
          <Legend
            wrapperStyle={{ fontSize: "12px", color: "var(--text-secondary)" }}
          />
          <Bar
            yAxisId="churn"
            dataKey="additions"
            name="Additions"
            fill="#10b981"
            radius={[4, 4, 0, 0]}
            maxBarSize={28}
          />
          <Bar
            yAxisId="churn"
            dataKey="deletions"
            name="Deletions"
            fill="#ef4444"
            radius={[4, 4, 0, 0]}
            maxBarSize={28}
          />
          <Line
            yAxisId="commits"
            type="monotone"
            dataKey="commit_count"
            name="Commits"
            stroke="#3b82f6"
            strokeWidth={2}
            dot={{ r: 3, fill: "#3b82f6" }}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
