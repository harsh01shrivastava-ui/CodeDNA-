import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { ContributorMetrics } from "../../types/api.ts";
import { formatNumber, formatPercent } from "../../utils/format.ts";

export interface ContributorChartProps {
  contributors: ContributorMetrics[];
}

/**
 * Horizontal bar chart showing top contributors ranked by commit count.
 */
export function ContributorChart({ contributors }: ContributorChartProps) {
  if (contributors.length === 0) {
    return (
      <div
        className="flex h-64 items-center justify-center text-sm"
        style={{ color: "var(--text-muted)" }}
      >
        No contributor activity available.
      </div>
    );
  }

  const topContributors = contributors.slice(0, 10).map((c) => ({
    label: c.name || c.email || "Unknown",
    commits: c.commit_count,
    share: c.commit_share,
    churn: c.total_churn,
  }));

  const chartHeight = Math.max(220, topContributors.length * 36);

  return (
    <div style={{ height: chartHeight }} className="w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={topContributors}
          layout="vertical"
          margin={{ top: 4, right: 24, left: 8, bottom: 4 }}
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
            width={110}
            tick={{ fill: "var(--text-secondary)", fontSize: 11 }}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip
            cursor={{ fill: "rgba(148, 163, 184, 0.1)" }}
            formatter={(value: number, _name: string, props: { payload?: { share?: number; churn?: number } }) => {
              const shareText =
                props.payload?.share !== undefined
                  ? ` (${formatPercent(props.payload.share, 0)})`
                  : "";
              const churnText =
                props.payload?.churn !== undefined
                  ? ` • ${formatNumber(props.payload.churn)} churn`
                  : "";
              return [`${formatNumber(value)} commits${shareText}${churnText}`, "Activity"];
            }}
            contentStyle={{
              backgroundColor: "var(--surface-panel)",
              borderColor: "var(--border-subtle)",
              borderRadius: "8px",
              color: "var(--text-primary)",
              fontSize: "12px",
            }}
            itemStyle={{ color: "var(--text-primary)" }}
          />
          <Bar
            dataKey="commits"
            fill="#8b5cf6"
            radius={[0, 6, 6, 0]}
            barSize={20}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
