import { z } from "zod";
import { job } from "./job";
const points = z.array(z.array(z.number()));
const plot = z.object({
  actual: points.optional(),
  times: z.array(z.string()).optional(),
  residuals: points.optional(),
  bias: z.number().optional(),
  spread: z.number().optional(),
  labels: z.array(z.string()).optional(),
  matrix: points.optional(),
  curves: z
    .array(z.object({ label: z.string(), roc: points, pr: points }))
    .optional(),
  sizes: z.array(z.number()).optional(),
  noise: z.number().optional(),
});
const report = z.object({
  metrics: z.record(z.string(), z.number()),
  folds: z.array(z.number()),
  learning: z.array(z.tuple([z.number(), z.number().nullable(), z.number()])),
  plot,
  rows: z.number(),
  latency: z.number(),
  fit_seconds: z.number().optional(),
  size: z.number(),
  params: z.record(z.string(), z.unknown()),
});
export const evaluation = job.extend({
  selected: z.uuid().nullable(),
  results: z.array(
    job.shape.results.element.extend({ report: report.optional() }),
  ),
  trials: z.array(
    z.object({
      algorithm: z.string(),
      parameter: z.string(),
      value: z.union([z.number(), z.boolean()]),
      score: z.number().nullable(),
    }),
  ),
});
export type EvaluationData = z.infer<typeof evaluation>;
export type Row = EvaluationData["results"][number];
export const lower = (metric: string) =>
  ["MAE", "MSE", "RMSE", "log loss", "Davies-Bouldin", "MAPE (%)"].includes(
    metric,
  );
export const fmt = (value?: number | null) =>
  value == null ? "—" : Number(value.toPrecision(5)).toString();
export function rank(rows: Row[], metric: string) {
  const direction = lower(metric) ? 1 : -1;
  return [...rows].sort((a, b) => {
    const x = a.report?.metrics[metric],
      y = b.report?.metrics[metric];
    if (x === undefined) return y === undefined ? 0 : 1;
    return y === undefined ? -1 : direction * (x - y);
  });
}
export function indicator(row: Row, baseline: Row | undefined, metric: string) {
  const last = row.report?.learning.at(-1);
  const score = row.validation;
  if (!last || last[1] === null || score === undefined || row === baseline)
    return null;
  const sign = lower(metric) ? -1 : 1;
  const margin = lower(metric)
    ? Math.max(0.000001, Math.abs(last[2]) * 0.2)
    : 0.1;
  if ((last[1] - last[2]) * sign > margin)
    return "Possible overfitting · large training advantage on the last fold.";
  if (
    baseline?.validation !== undefined &&
    (score - baseline.validation) * sign <= 0
  )
    return "Possible underfitting · no improvement over baseline and a small training advantage.";
  return null;
}
