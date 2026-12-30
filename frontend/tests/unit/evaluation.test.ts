import { test, expect } from "vitest";
import { rank, indicator, type Row } from "../../src/features/training/metrics";
function row(value: number, train = value): Row {
  return {
    algorithm: "candidate",
    duration: 1,
    error: null,
    id: String(value),
    validation: value,
    test: 1 - value,
    report: {
      metrics: { accuracy: value, RMSE: value },
      plot: {},
      latency: 1,
      rows: 4,
      size: 12,
      folds: [value],
      params: {},
      learning: [[12, train, value]],
    },
  };
}
test("validation ranking ignores holdout scores and puts missing values last", () => {
  const missing = { ...row(0), report: undefined };
  const rows = [missing, row(0.25), row(0.75)];
  expect(rank(rows, "accuracy").map((r) => r.id)).toEqual([
    "0.75",
    "0.25",
    "0",
  ]);
  expect(rank(rows, "RMSE").map((r) => r.id)).toEqual(["0.25", "0.75", "0"]);
  expect(rows[0]).toBe(missing);
});
test("fit indicators respect objective direction", () => {
  expect(indicator(row(0.5, 0.95), row(0.25), "accuracy")).toMatch(
    /overfitting/,
  );
  expect(indicator(row(0.6, 0.57), row(0.5), "RMSE")).toMatch(/underfitting/);
  expect(indicator(row(0.1, 0.1), row(0.2), "RMSE")).toBeNull();
});
