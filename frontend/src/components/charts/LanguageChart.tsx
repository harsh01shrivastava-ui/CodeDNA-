import {
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
} from "recharts";
import { formatNumber, formatPercent } from "../../utils/format.ts";

const PALETTE = [
  "#3b82f6",
  "#10b981",
  "#f59e0b",
  "#8b5cf6",
  "#ec4899",
  "#06b6d4",
  "#f97316",
  "#64748b",
];

export interface LanguageChartProps {
  languageCounts: Record<string, number>;
}

interface LanguageDatum {
  name: string;
  count: number;
  share: number;
  color: string;
}

/**
 * Donut chart + legend showing repository file distribution by programming language.
 */
export function LanguageChart({ languageCounts }: LanguageChartProps) {
  const entries = Object.entries(languageCounts).filter(([, count]) => count > 0);
  const total = entries.reduce((sum, [, count]) => sum + count, 0);

  if (total === 0) {
    return (
      <div
        className="flex h-60 items-center justify-center text-sm"
        style={{ color: "var(--text-muted)" }}
      >
        No language data available.
      </div>
    );
  }

  // Keep top 7 languages distinct and roll the rest into "Other".
  const sorted = [...entries].sort((a, b) => b[1] - a[1]);
  const top = sorted.slice(0, 7);
  const remainder = sorted.slice(7).reduce((sum, [, count]) => sum + count, 0);

  const data: LanguageDatum[] = top.map(([name, count], idx) => ({
    name,
    count,
    share: count / total,
    color: PALETTE[idx % PALETTE.length],
  }));
  if (remainder > 0) {
    data.push({
      name: "Other",
      count: remainder,
      share: remainder / total,
      color: PALETTE[PALETTE.length - 1],
    });
  }

  return (
    <div className="grid grid-cols-1 items-center gap-4 sm:grid-cols-[200px_1fr]">
      <div className="h-52 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={data}
              dataKey="count"
              nameKey="name"
              innerRadius={52}
              outerRadius={80}
              paddingAngle={2}
              stroke="var(--surface-panel)"
              strokeWidth={2}
            >
              {data.map((entry) => (
                <Cell key={entry.name} fill={entry.color} />
              ))}
            </Pie>
            <Tooltip
              formatter={(value: number, name: string) => [
                `${formatNumber(value)} file${value === 1 ? "" : "s"} (${formatPercent(value / total)})`,
                name,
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
          </PieChart>
        </ResponsiveContainer>
      </div>

      <ul className="space-y-2 text-xs">
        {data.map((entry) => (
          <li
            key={entry.name}
            className="flex items-center justify-between gap-3"
          >
            <span className="flex min-w-0 items-center gap-2">
              <span
                className="h-2.5 w-2.5 shrink-0 rounded-sm"
                style={{ backgroundColor: entry.color }}
              />
              <span
                className="truncate font-medium"
                style={{ color: "var(--text-primary)" }}
              >
                {entry.name}
              </span>
            </span>
            <span
              className="shrink-0 font-mono"
              style={{ color: "var(--text-muted)" }}
            >
              {formatNumber(entry.count)} ({formatPercent(entry.share, 0)})
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
