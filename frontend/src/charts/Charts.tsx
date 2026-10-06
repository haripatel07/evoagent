import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { DiversityRow, ProgressionSeries } from "../types/api";
import { formatNumber } from "../lib/format";

const SERIES_COLORS = ["#2a6fb5", "#2f9e6e", "#a16207", "#8b3a62", "#5b6472", "#1f7a8c"];

/** Generation-by-generation fitness for one or more recorded runs. */
export function FitnessChart({ series }: { series: ProgressionSeries[] }) {
  const generations = Math.max(0, ...series.map((entry) => entry.points.length));
  const rows = Array.from({ length: generations }, (_, index) => {
    const row: Record<string, number | null> = { generation: index };
    series.forEach((entry, seriesIndex) => {
      const point = entry.points[index];
      row[`best_${seriesIndex}`] = point?.best_fitness ?? null;
      row[`avg_${seriesIndex}`] = point?.average_fitness ?? null;
    });
    return row;
  });

  const lines = series.flatMap((entry, index) => {
    const color = SERIES_COLORS[index % SERIES_COLORS.length];
    return [
      <Line
        key={`best-${entry.series}`}
        type="monotone"
        dataKey={`best_${index}`}
        name={`${entry.series} — best`}
        stroke={color}
        strokeWidth={2}
        dot={false}
        connectNulls={false}
        isAnimationActive={false}
      />,
      <Line
        key={`avg-${entry.series}`}
        type="monotone"
        dataKey={`avg_${index}`}
        name={`${entry.series} — average`}
        stroke={color}
        strokeWidth={1.5}
        strokeDasharray="5 4"
        dot={false}
        connectNulls={false}
        isAnimationActive={false}
      />,
    ];
  });

  return (
    <ResponsiveContainer width="100%" height={300}>
      <LineChart data={rows} margin={{ top: 8, right: 16, bottom: 8, left: -12 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="var(--grid)" />
        <XAxis dataKey="generation" />
        <YAxis domain={[0, 1]} tickFormatter={(value: number) => value.toFixed(1)} />
        <Tooltip formatter={(value: unknown, name: string) => [formatNumber(Number(value)), name]} />
        <Legend />
        {lines}
      </LineChart>
    </ResponsiveContainer>
  );
}

/** Recorded population diversity per generation (values are never interpolated). */
export function DiversityChart({ rows }: { rows: DiversityRow[] }) {
  const data = rows.map((row) => ({
    generation: row.generation,
    diversity: row.diversity,
  }));

  return (
    <ResponsiveContainer width="100%" height={260}>
      <LineChart data={data} margin={{ top: 8, right: 16, bottom: 8, left: -12 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="var(--grid)" />
        <XAxis dataKey="generation" />
        <YAxis domain={[0, 1]} tickFormatter={(value: number) => value.toFixed(2)} />
        <Tooltip formatter={(value: unknown, name: string) => [formatNumber(Number(value)), name]} />
        <Legend />
        <Line
          type="monotone"
          dataKey="diversity"
          name="Diversity"
          stroke="#2a6fb5"
          strokeWidth={2}
          dot={{ r: 3 }}
          isAnimationActive={false}
        />
        <ReferenceLine y={0.5} stroke="#a16207" strokeDasharray="6 4" label={{ value: "trigger < 0.5", position: "insideTopRight", fill: "var(--text-muted)", fontSize: 11 }} />
      </LineChart>
    </ResponsiveContainer>
  );
}

/**
 * Single-metric comparison across explicitly selected experiments. Values that
 * were not recorded are dropped from the chart and listed as "Not recorded" in
 * the accompanying table - a bar is never drawn for missing data.
 */
export function ComparisonBars({
  data,
  color = "#2a6fb5",
}: {
  data: { label: string; value: number | null }[];
  color?: string;
}) {
  const plotted = data
    .filter((row) => row.value !== null && Number.isFinite(row.value as number))
    .map((row) => ({ label: row.label, value: row.value as number }));

  return (
    <ResponsiveContainer width="100%" height={280}>
      <BarChart data={plotted} margin={{ top: 8, right: 16, bottom: 8, left: -12 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="var(--grid)" />
        <XAxis dataKey="label" interval={0} angle={-18} textAnchor="end" height={70} tick={{ fontSize: 11 }} />
        <YAxis domain={[0, "auto"]} tickFormatter={(value: number) => value.toFixed(2)} />
        <Tooltip formatter={(value: unknown) => formatNumber(Number(value))} />
        <Bar dataKey="value" isAnimationActive={false}>
          {plotted.map((row) => (
            <Cell key={row.label} fill={color} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
