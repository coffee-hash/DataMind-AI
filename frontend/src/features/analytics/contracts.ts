import { z } from "zod";
const entry = z.object({ id: z.uuid(), created: z.string(), sql: z.string() });
export const saved = entry.extend({ name: z.string() });
const run = entry.extend({
  question: z.string().nullable(),
  source: z.string(),
});
export const catalog = z.object({
  provider: z.enum(["offline", "ollama"]),
  saved: z.array(saved),
  history: z.array(run),
});
export const result = run.extend({
  columns: z.array(z.string()),
  rows: z.array(
    z.array(z.union([z.string(), z.number(), z.boolean(), z.null()])),
  ),
  limited: z.boolean(),
  summary: z.string(),
  attempts: z.number(),
  chart: z
    .object({
      kind: z.enum(["metrics", "bar", "line", "scatter"]),
      x: z.number(),
      y: z.number(),
    })
    .nullable(),
});
export type Result = z.infer<typeof result>;
export function insertColumn(
  sql: string,
  name: string,
  start: number,
  end: number,
) {
  const token = '"' + name.replaceAll('"', '""') + '"';
  return {
    value: sql.slice(0, start) + token + sql.slice(end),
    cursor: start + token.length,
  };
}
export function plotData({
  columns,
  rows,
  chart,
}: Pick<Result, "columns" | "rows" | "chart">) {
  if (!chart) return null;
  const safe = (s: unknown) =>
    typeof s === "number"
      ? s
      : s === null
        ? null
        : String(s)
            .replaceAll("&", "&amp;")
            .replaceAll("<", "&lt;")
            .replaceAll(">", "&gt;");
  const { kind, x, y } = chart;
  const metrics = kind === "metrics";
  const cap = metrics || kind === "bar" ? 40 : 1000;
  const pairs = metrics
    ? columns.map((name, i) => [name, rows[0][i]])
    : rows.map((row) => [row[x], row[y]]);
  if (kind === "line")
    pairs.sort((a, b) => String(a[0]).localeCompare(String(b[0])));
  const items = pairs.slice(0, cap);
  return {
    title: metrics ? "Values by field" : columns[y] + " by " + columns[x],
    x: metrics ? "Field" : String(safe(columns[x])),
    y: metrics ? "Value" : String(safe(columns[y])),
    limited: pairs.length > cap,
    traces: [
      {
        type: metrics || kind === "bar" ? "bar" : "scatter",
        mode: kind === "line" ? "lines+markers" : "markers",
        x: items.map((p) => safe(p[0]) ?? "NULL"),
        y: items.map((p) => p[1]),
      },
    ],
  };
}
