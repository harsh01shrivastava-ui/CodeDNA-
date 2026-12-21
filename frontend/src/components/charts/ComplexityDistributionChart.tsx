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

export interface ComplexityBucketItem {
  cyclomatic_complexity: number;
}

export interface ComplexityDistributionChartProps {
  functions: ComplexityBucketItem[];
  threshold: number;
}

interface BucketDatum {
  label: string;
  count: number;
  color: string;
}

/**
 * Histogram grouping functions/methods by McCabe cyclomatic complexity range.
 */
export function ComplexityDistributionChart({
  functions,
  threshold,
}: ComplexityDistributionChartProps) {
  if (functions.length === 0) {
    return (
      <div
        className="flex h-60 items-center justify-center text-sm"
        style={{ color: "var(--text-muted)" }}
      >
        No functions or methods found to chart.
      </div>
    );
  }

  const buckets: BucketDatum[] = [
    { label: "1–3 (Low)", count: 0, color: "#10b981" },
    { label: "4–6", count: 0, color: "#3b82f6" },
    { label: "7–10", count: 0, color: "#f59e0b" },
    { label: "11–20", count: 0, color: "#f97316" },
    { label: "21+ (High)", count: 0, color: "#ef4444" },
  ];

  for (const fn of functions) {
    const c = fn.cyclomatic_complexity;
    if (c <= 3) buckets[0].count += 1;
    else if (c <= 6) buckets[1].count += 1;
    else if (c <= 10) buckets[2].count += 1;
    else if (c <= 20) buckets[3].count += 1;
    else buckets[4].count += 1;
  }

  const aboveThreshold = functions.filter(
    (fn) => fn.cyclomatic_complexity > threshold,
  ).length;

  return (
    <div className="space-y-3">
      <div className="h-56 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={buckets}
            margin={{ top: 8, right: 16, left: 0, bottom: 4 }}
          >
            <CartesianGrid
              stroke="var(--border-subtle)"
              strokeDasharray="3 3"
              vertical={false}
            />
            <XAxis
              dataKey="label"
              tick={{ fill: "var(--text-secondary)", fontSize: 11 }}
              axisLine={{ stroke: "var(--border-subtle)" }}
              tickLine={false}
            />
            <YAxis
              allowDecimals={false}
              tick={{ fill: "var(--text-muted)", fontSize: 11 }}
              axisLine={{ stroke: "var(--border-subtle)" }}
              tickLine={{ stroke: "var(--border-subtle)" }}
            />
            <Tooltip
              cursor={{ fill: "rgba(148, 163, 184, 0.1)" }}
              formatter={(value: number) => [
                `${formatNumber(value)} function${value === 1 ? "" : "s"}`,
                "Count",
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
            <Bar dataKey="count" radius={[6, 6, 0, 0]} maxBarSize={56}>
              {buckets.map((bucket) => (
                <Cell key={bucket.label} fill={bucket.color} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      <p className="text-xs" style={{ color: "var(--text-muted)" }}>
        Configured complexity threshold:{" "}
        <strong className="font-mono" style={{ color: "var(--text-primary)" }}>
          {threshold}
        </strong>{" "}
        • Flagged above threshold:{" "}
        <strong className="font-mono" style={{ color: "var(--text-primary)" }}>
          {formatNumber(aboveThreshold)}
        </strong>
      </p>
    </div>
  );
}
