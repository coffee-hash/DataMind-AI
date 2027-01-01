import { z } from "zod";
import { result } from "../analytics/contracts";

export const conversation = z.object({
  id: z.uuid(),
  title: z.string(),
  updated: z.string(),
});
export const catalog = z.object({
  provider: z.string(),
  embedding: z.string(),
  items: z.array(conversation),
});
const table = result.pick({ columns: true, rows: true, chart: true });
export type Grid = z.infer<typeof table>;
export const message = z.object({
  id: z.uuid(),
  role: z.enum(["user", "assistant"]),
  content: z.string(),
  tool: z.string().nullable(),
  status: z.string().nullable(),
  job: z.uuid().nullable(),
  provider: z.string().optional(),
  sources: z
    .array(
      z.object({ key: z.string(), title: z.string(), excerpt: z.string() }),
    )
    .optional(),
  sql: z.string().nullish(),
  table: table.nullish(),
  plan: z
    .object({
      target: z.string(),
      features: z.array(z.string()),
      task: z.string(),
      algorithms: z.array(z.string()),
      folds: z.number(),
      metric: z.string(),
      seconds: z.number(),
      test_percent: z.number(),
      seed: z.number(),
    })
    .nullish(),
});
export type Reply = z.infer<typeof message>;
export const history = z.object({
  messages: z.array(message),
  before: z.number().nullable(),
});
export const event = z.discriminatedUnion("event", [
  z.object({ event: z.literal("status"), data: z.string() }),
  z.object({ event: z.literal("delta"), data: z.string() }),
  z.object({ event: z.literal("error"), data: z.string() }),
  z.object({ event: z.literal("complete"), data: message }),
]);
export function arrange(
  rows: Grid["rows"],
  term: string,
  index: number,
  desc: boolean,
) {
  const filtered = rows.filter((row) =>
    row.some((v) =>
      String(v ?? "NULL")
        .toLowerCase()
        .includes(term.trim().toLowerCase()),
    ),
  );
  if (index < 0) return filtered;
  return filtered.sort((left, right) => {
    const a = left[index],
      b = right[index];
    const cmp =
      typeof a === "number" && typeof b === "number"
        ? a - b
        : String(a).localeCompare(String(b), undefined, { numeric: true });
    return desc ? -cmp : cmp;
  });
}
