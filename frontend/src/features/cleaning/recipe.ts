import { z } from "zod";

export const groups: Record<string, Record<string, string>> = {
  "Missing values": {
    mean: "Mean imputation",
    median: "Median imputation",
    mode: "Mode imputation",
    constant: "Constant fill",
    knn: "KNN imputation",
    forward: "Forward fill",
    backward: "Backward fill",
    drop_rows: "Remove rows with gaps",
    drop_columns: "Remove columns",
  },
  Encoding: {
    one_hot: "One-hot encoding",
    ordinal: "Ordinal encoding",
    frequency: "Frequency encoding",
    label: "Target label encoding",
    target_encode: "Cross-fitted target encoding",
  },
  Scaling: {
    standard: "StandardScaler",
    minmax: "MinMaxScaler",
    robust: "RobustScaler",
    normalize: "L2 normalization",
  },
  Outliers: {
    iqr: "IQR clipping",
    zscore: "Z-score clipping",
    isolation: "Isolation Forest flag",
    winsor: "Winsorization",
    clip: "Fixed clipping",
  },
  "Feature engineering": {
    polynomial: "Polynomial features",
    datetime: "Date and time components",
    bin: "Equal-width binning",
    log: "Log (1 + x)",
    sqrt: "Square root",
    square: "Square",
    absolute: "Absolute value",
    correlation: "Correlation filter",
    variance: "Variance threshold",
    kbest: "SelectKBest",
    rfe: "Recursive feature elimination",
    pca: "PCA",
  },
  "Class balance": {
    smote: "SMOTE",
    oversample: "Random oversampling",
    undersample: "Random undersampling",
    class_weight: "Balanced class weights",
  },
};
export const titles: Record<string, string> = Object.assign(
  {},
  ...Object.values(groups),
);
export const kFields: Record<string, string> = {
  knn: "Neighbors",
  smote: "Neighbors",
  polynomial: "Degree (2 or 3)",
  bin: "Bins",
  pca: "Components",
  rfe: "Features to keep",
  kbest: "Features to keep",
};
export const thresholds: Record<string, [string, number]> = {
  iqr: ["IQR multiplier", 1.5],
  zscore: ["Standard deviations", 3],
  isolation: ["Contamination fraction", 0.05],
  winsor: ["Fraction per tail", 0.05],
  variance: ["Minimum variance", 0],
  correlation: ["Absolute correlation", 0.9],
};
const step = z.object({
  op: z.string(),
  columns: z.array(z.string()),
  enabled: z.boolean(),
  k: z.number(),
  value: z.string(),
  threshold: z.number(),
  lower: z.number(),
  upper: z.number(),
});
const config = z.object({
  schema_version: z.literal(1),
  mode: z.enum(["explore", "predict"]),
  task: z.enum(["classification", "regression"]),
  target: z.string().nullable(),
  time: z.string().nullable(),
  group: z.string().nullable(),
  seed: z.number(),
  steps: z.array(step),
});
export type Config = z.infer<typeof config>;
export type Step = z.infer<typeof step>;
export const initial: Config = {
  schema_version: 1,
  mode: "explore",
  target: null,
  task: "classification",
  time: null,
  group: null,
  seed: 42,
  steps: [],
};
export function create(op: string): Step {
  return {
    op,
    enabled: true,
    columns: [],
    k: op === "bin" ? 5 : 2,
    threshold: thresholds[op]?.[1] ?? 0,
    lower: 0,
    upper: 1,
    value: "",
  };
}
export function allowed(op: string, c: Config) {
  if (op === "forward" && c.mode === "predict") return Boolean(c.time);
  if (op === "label" || op in groups["Class balance"])
    return c.mode === "predict" && c.task === "classification";
  if (["target_encode", "kbest", "rfe"].includes(op))
    return c.mode === "predict" && !(op === "target_encode" && c.time);
  return c.mode === "explore" || !["drop_rows", "backward"].includes(op);
}
export const recipe = z.object({
  id: z.uuid(),
  name: z.string(),
  version_id: z.uuid(),
  created_at: z.string(),
  config,
});
export const history = z.object({
  items: z.array(recipe.extend({ dataset: z.string(), number: z.number() })),
  more: z.boolean(),
});
export const suggestions = z.object({
  steps: z.array(step),
  reasons: z.array(z.string()),
  rows: z.number(),
});
const frame = z.object({
  rows: z.number(),
  missing: z.number(),
  columns: z.array(z.string()),
  values: z.array(z.array(z.string().nullable())),
});
export const comparison = z.object({
  before: frame,
  after: frame,
  sizes: z.array(z.number()),
  weights: z.array(z.tuple([z.string(), z.number()])),
  labels: z.array(z.string()),
});
export type Comparison = z.infer<typeof comparison>;
export const stored = z.object({ recipe, comparison });

export type Timeline = { past: Config[]; current: Config; future: Config[] };
export function edit(
  state: Timeline,
  next: Config | "undo" | "redo",
): Timeline {
  const { past, current, future } = state;
  if (next === "undo")
    return past.length
      ? {
          past: past.slice(0, -1),
          current: past.at(-1)!,
          future: [current, ...future],
        }
      : state;
  if (next === "redo")
    return future.length
      ? {
          past: [...past, current],
          current: future[0],
          future: future.slice(1),
        }
      : state;
  return { past: [...past.slice(-49), current], current: next, future: [] };
}
