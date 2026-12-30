import { z } from "zod";
export const job = z.object({
  id: z.uuid(),
  created: z.string(),
  state: z.string(),
  stage: z.string(),
  progress: z.number(),
  duration: z.number(),
  config: z
    .object({
      task: z.string(),
      metric: z.string(),
      target: z.string().nullable(),
      folds: z.number(),
      source_job: z.uuid().optional(),
      review: z
        .object({
          method: z.enum(["grid", "random", "optuna"]),
          trials: z.number(),
          seconds: z.number(),
        })
        .optional(),
      algorithms: z.array(z.string()),
    })
    .passthrough(),
  results: z.array(
    z.object({
      id: z.uuid(),
      algorithm: z.string(),
      error: z.string().nullable(),
      duration: z.number(),
      validation: z.number().optional(),
      test: z.number().optional(),
    }),
  ),
});
