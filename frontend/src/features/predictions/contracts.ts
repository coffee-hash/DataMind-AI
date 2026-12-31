import { z } from "zod";
const value = z.union([z.string(), z.boolean(), z.number(), z.null()]);
export const catalog = z.object({
  models: z.array(
    z.object({
      id: z.uuid(),
      algorithm: z.string(),
      task: z.string(),
      target: z.string().nullable(),
      created: z.string(),
      registered: z.boolean(),
      selected: z.boolean(),
    }),
  ),
});
export const schema = z.object({
  fields: z.array(
    z.object({
      name: z.string(),
      kind: z.string(),
      examples: z.array(value),
      value,
    }),
  ),
  classes: z.array(z.string()),
});
export type Schema = z.infer<typeof schema>;
export type Row = Record<string, z.infer<typeof value>>;
const entry = z.object({
  id: z.uuid(),
  created: z.string(),
  mode: z.string(),
  count: z.number(),
});
export const history = z.object({ items: z.array(entry) });
const analysis = z.object({
  method: z.string(),
  target: z.string(),
  base: z.number(),
  scores: z.array(z.number()),
  sample: z.number(),
  reference: z.number(),
  summary: z.string(),
  changed: z.array(z.string()),
  permutation: z.string().nullable(),
  feature: z.string(),
  partial: z.array(z.tuple([value, z.number()])),
  features: z.array(
    z.object({
      name: z.string(),
      importance: z.number(),
      permutation: z.number().nullable(),
      local: z.array(z.number()),
      summary: z.array(z.number()),
      observations: z.array(value),
    }),
  ),
});
export const result = entry.extend({
  rows: z.array(
    z.object({
      inputs: z.record(z.string(), value),
      prediction: value,
      probabilities: z.record(z.string(), z.number()).nullable(),
    }),
  ),
  analysis: analysis.optional(),
});
export type Result = z.infer<typeof result>;
export function defaults(fields: Schema["fields"]): Row {
  return Object.fromEntries(fields.map((f) => [f.name, f.value]));
}
export function waterfall(a: z.infer<typeof analysis>) {
  const sorted = a.features
    .map((f) => ({ name: f.name, v: f.local[0] }))
    .sort((l, r) => Math.abs(r.v) - Math.abs(l.v));
  const items = sorted.slice(0, 7);
  if (sorted.length > 7)
    items.push({
      name: "Remaining features",
      v: sorted.slice(7).reduce((n, f) => n + f.v, 0),
    });
  return {
    type: "waterfall",
    orientation: "h",
    measure: ["absolute", ...items.map(() => "relative"), "total"],
    x: [a.base, ...items.map((i) => i.v), 0],
    y: ["Reference", ...items.map((i) => escapeLabel(i.name)), "Output"],
  };
}
export function escapeLabel(v: unknown) {
  return typeof v === "number"
    ? v
    : String(v ?? "Missing")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;");
}
