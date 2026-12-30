import { z } from "zod";

const number = z.number();
const optional = number.nullable();
const label = z.string().nullable();
const column = z.object({
  index: number,
  name: z.string(),
  dtype: z.string(),
  semantic: z.string(),
  valid: number,
  missing: number,
  distinct: number,
  singletons: number,
  cardinality: optional,
  minimum: label,
  maximum: label,
  mode: label,
  mode_ties: number,
  minority: number,
  frequencies: z.array(z.object({ value: z.string(), count: number })),
  inferred: label,
  invalid: optional,
  checked: number,
  variants: number,
  examples: z.array(z.array(z.string())),
  numbers: z
    .object({
      mean: optional,
      median: optional,
      q1: optional,
      q3: optional,
      std: optional,
      variance: optional,
      skewness: optional,
      kurtosis: optional,
      lower: optional,
      upper: optional,
      outliers: optional,
      histogram: z.array(z.object({ from: number, to: number, count: number })),
    })
    .nullable(),
});
const weights = z.record(z.string(), number);
export const result = z.object({
  version_id: z.uuid(),
  created_at: z.string(),
  digest: z.string(),
  report: z.object({
    rows: number,
    width: number,
    memory: number,
    missing: number,
    duplicates: number,
    missing_percent: number,
    duplicate_percent: number,
    sample_size: number,
    seed: number,
    types: z.object({ numeric: number, categorical: number, datetime: number }),
    score: number,
    active_weight: number,
    target: optional,
    weights,
    defaults: weights,
    columns: z.array(column),
    checks: z.array(
      z.object({
        key: z.string(),
        title: z.string(),
        rule: z.string(),
        action: z.string(),
        hits: number,
        total: number,
        unit: z.string(),
        affected: z.array(number),
        reason: label,
        sampled: z.boolean(),
        weight: number,
        deduction: number,
      }),
    ),
    correlations: z.array(z.object({ a: number, b: number, r: number })),
  }),
});
export type Report = z.infer<typeof result>["report"];
export type Column = z.infer<typeof column>;
export type Settings = Partial<Pick<Report, "weights" | "target">>;
export const fmt = (n: number | null | undefined) =>
  n == null
    ? "—"
    : n.toLocaleString(undefined, { maximumSignificantDigits: 6 });
export const pct = (n: number) =>
  n > 0 && n < 0.01 ? "<0.01%" : +n.toFixed(2) + "%";
