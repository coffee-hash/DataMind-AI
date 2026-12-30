import { z } from "zod";

export const kinds = {
  histogram: "Histogram",
  bar: "Bar chart",
  line: "Line chart",
  scatter: "Scatter plot",
  box: "Box plot",
  violin: "Violin plot",
  pie: "Pie chart",
  heatmap: "Correlation heatmap",
  pair: "Pair plot",
  area: "Area chart",
  bubble: "Bubble chart",
  missing: "Missing value matrix",
};
export const filters = {
  equals: "Equals",
  contains: "Contains",
  gt: "Greater than",
  lt: "Less than",
  missing: "Is missing",
  present: "Is present",
};
export const methods = {
  welch: "Welch’s t-test",
  chi2: "Chi-square test",
  anova: "One-way ANOVA",
  shapiro: "Shapiro–Wilk",
  normaltest: "D’Agostino–Pearson",
};
export const aggregations = {
  count: "Count rows",
  mean: "Mean",
  sum: "Sum",
  median: "Median",
  min: "Minimum",
  max: "Maximum",
};
export const periods = {
  raw: "Original values",
  day: "Day",
  week: "Week",
  month: "Month",
  year: "Year",
};
export const matrix = ["heatmap", "pair", "missing"];
export const grouped = ["bar", "pie", "line", "area"];
export const points = ["scatter", "bubble"];
const text = z.string(),
  num = z.number(),
  val = z.union([text, num]);
const filter = z.object({
  column: text,
  op: z.enum(Object.keys(filters) as (keyof typeof filters)[]),
  value: text,
});
const config = z.object({
  kind: z.enum(Object.keys(kinds) as (keyof typeof kinds)[]),
  x: text.nullable(),
  y: text.nullable(),
  color: text.nullable(),
  size: text.nullable(),
  columns: z.array(text),
  title: text,
  width: num,
  height: num,
  filters: z.array(filter),
  aggregation: z.enum(
    Object.keys(aggregations) as (keyof typeof aggregations)[],
  ),
  period: z.enum(Object.keys(periods) as (keyof typeof periods)[]),
  method: z.enum(["pearson", "spearman"]),
});
const stat = z.object({
  name: text,
  kind: z.enum(["numeric", "category", "date"]),
  n: num,
  unique: num,
  missing: num,
  mode: text.optional(),
  frequency: num.optional(),
  mean: num.nullish(),
  std: num.nullish(),
  quantiles: z.array(num.nullable()).optional(),
  start: text.optional(),
  end: text.optional(),
});
const series = z.object({
  name: text.optional(),
  x: z.array(val),
  y: z.array(val).optional(),
  z: z.array(z.array(num.nullable())).optional(),
  ranges: z.array(text).optional(),
  sizes: z.array(num).optional(),
  counts: z.union([z.array(num), z.array(z.array(num))]).optional(),
});
export const card = z.object({
  id: z.uuid().optional(),
  config,
  rows: num,
  notes: z.array(text),
  series: z.array(series),
});
export const board = z.object({
  rows: num,
  insights: z.array(text),
  stats: z.array(stat),
  automatic: z.array(card),
  saved: z.array(card),
});
export const hypothesis = z.object({
  label: text,
  n: num,
  excluded: num,
  statistic: num,
  p: num,
  effect: z.object({ name: text, value: num }).nullable(),
  groups: z.array(z.object({ name: text, n: num, mean: num.nullable() })),
  assumptions: z.array(text),
  warnings: z.array(text),
});
export type Chart = z.infer<typeof config>;
export type Plot = z.infer<typeof card>;
export type Filter = z.infer<typeof filter>;
export type Stat = z.infer<typeof stat>;
export type Series = z.infer<typeof series>;
export const fmt = (x: number | null | undefined) =>
  x == null
    ? "—"
    : x.toLocaleString(undefined, { maximumSignificantDigits: 6 });
export function initial(kind: Chart["kind"], stats: Stat[]): Chart {
  const nums = stats.filter((s) => s.kind === "numeric").map((s) => s.name);
  const names = stats.map((s) => s.name);
  const date = stats.find((s) => s.kind === "date");
  const categorical = stats.find(
    (s) => s.kind === "category" && s.unique <= 30,
  );
  const multiple = matrix.includes(kind);
  const trend = kind === "line" || kind === "area";
  const x = multiple
    ? null
    : trend
      ? (date?.name ?? names[0])
      : grouped.includes(kind)
        ? (categorical?.name ?? names[0])
        : (nums[0] ?? null);
  const y = nums.find((n) => n !== x) ?? nums[0] ?? null;
  return {
    kind,
    x,
    y: points.includes(kind) || trend ? y : null,
    size: kind === "bubble" ? (nums[2] ?? nums[0] ?? null) : null,
    color: null,
    aggregation: trend && y ? "mean" : "count",
    period: "raw",
    method: "pearson",
    columns: multiple
      ? kind === "missing"
        ? names.slice(0, 12)
        : nums.slice(0, kind === "pair" ? 3 : 8)
      : [],
    filters: [],
    title: "",
    width: 720,
    height: 360,
  };
}
export function title(c: Chart) {
  return c.title.trim() || kinds[c.kind] + (c.x ? " · " + c.x : "");
}
