import { expect, test } from "vitest";
import {
  defaults,
  waterfall,
  type Result,
} from "../../src/features/predictions/contracts";

test("defaults preserve zero, false and missing values in model order", () => {
  expect(
    defaults(
      [0, false, null].map((value, i) => ({
        name: "f" + i,
        value,
        kind: "number",
        examples: [],
      })),
    ),
  ).toEqual({ f0: 0, f1: false, f2: null });
});
test("waterfall preserves the sum when grouping smaller signed contributions", () => {
  const features = Array.from({ length: 12 }, (_, i) => ({
    name: "<" + i + ">",
    local: [i - 5],
    summary: [],
    observations: [],
    permutation: null,
    importance: 0,
  }));
  const a: NonNullable<Result["analysis"]> = {
    method: "SHAP",
    base: 2,
    target: "prediction",
    scores: [8],
    sample: 1,
    reference: 1,
    summary: "",
    changed: [],
    features,
    partial: [],
    feature: "<0>",
    permutation: null,
  };
  const chart = waterfall(a);
  expect(chart.x.reduce((s, n) => s + n, 0)).toBe(8);
  expect(chart.y[1]).toBe("&lt;11&gt;");
  expect(chart.measure.at(-1)).toBe("total");
  expect(chart.y).toContain("Remaining features");
});
