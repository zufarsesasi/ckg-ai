import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { format, parseISO } from "date-fns";
import type { LlmUsageBucketT } from "@/lib/api/types";

export function UsageChart({
  data,
  groupBy,
}: {
  data: LlmUsageBucketT[];
  groupBy: "day" | "month";
}) {
  const fmt = (s: string) =>
    format(parseISO(s), groupBy === "day" ? "MMM d" : "MMM yyyy");

  const chartData = data.map((d) => ({
    bucket: d.bucket,
    label: fmt(d.bucket),
    cost: Number(d.total_cost ?? 0),
    tokens: (d.input_tokens ?? 0) + (d.output_tokens ?? 0),
  }));

  return (
    <ResponsiveContainer width="100%" height={288}>
      <AreaChart data={chartData} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} stroke="var(--hairline)" />
          <XAxis
            dataKey="label"
            tick={{ fontSize: 12, fill: "var(--muted-foreground)" }}
            tickLine={false}
            axisLine={false}
          />
          <YAxis
            tick={{ fontSize: 12, fill: "var(--muted-foreground)" }}
            tickLine={false}
            axisLine={false}
          />
          <Tooltip
            cursor={{ stroke: "var(--border)" }}
            contentStyle={{
              background: "var(--popover)",
              color: "var(--popover-foreground)",
              border: "none",
              borderRadius: 12,
              boxShadow: "var(--shadow-raised)",
              fontSize: 12,
            }}
            formatter={(v, name) => {
              const num = Number(v);
              return name === "cost"
                ? [`$${num.toFixed(4)}`, "Biaya"]
                : [num.toLocaleString(), "Token"];
            }}
          />
          <Area
            type="monotone"
            dataKey="cost"
            stroke="var(--primary)"
            fill="var(--primary)"
            fillOpacity={0.1}
            strokeWidth={2}
          />
        </AreaChart>
    </ResponsiveContainer>
  );
}
