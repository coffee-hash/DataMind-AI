import { z } from "zod";
export const epoch = z.object({
  epoch: z.number(),
  phase: z.string(),
  train: z.number(),
  validation: z.number(),
  accuracy: z.number().optional(),
  val_accuracy: z.number().optional(),
  best: z.number(),
  rate: z.number(),
  stopped: z.boolean(),
  device: z.string(),
  inputs: z.number(),
  outputs: z.number(),
});
export type Epoch = z.infer<typeof epoch>;
export const job = z.object({
  id: z.uuid(),
  created: z.string(),
  state: z.string(),
  stage: z.string(),
  progress: z.number(),
  duration: z.number(),
  epochs: z.array(epoch).optional(),
  config: z
    .object({
      task: z.string(),
      metric: z.string(),
      target: z.string().nullable(),
      folds: z.number(),
      network: z
        .object({ architecture: z.string(), epochs: z.number() })
        .passthrough()
        .nullish(),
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
