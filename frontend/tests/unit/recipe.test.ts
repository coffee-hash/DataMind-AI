import { test, expect } from "vitest";
import {
  initial,
  edit,
  create,
  allowed,
} from "../../src/features/cleaning/recipe";

test("draft history restores step settings and clears redo after branching", () => {
  const next = {
    ...initial,
    steps: [{ ...create("iqr"), columns: ["reading"] }],
  };
  const draft = edit({ past: [], current: initial, future: [] }, next);
  const back = edit(draft, "undo");
  expect(back.current).toEqual(initial);
  expect(edit(back, "redo").current.steps[0]).toMatchObject({
    columns: ["reading"],
    threshold: 1.5,
  });
  expect(edit(back, { ...initial, steps: [create("mode")] }).future).toEqual(
    [],
  );
});
test("supervised steps depend on prediction task and split", () => {
  expect(allowed("label", initial)).toBe(false);
  const predict = { ...initial, mode: "predict" as const };
  expect(allowed("smote", predict)).toBe(true);
  expect(allowed("smote", { ...predict, task: "regression" })).toBe(false);
  expect(allowed("backward", predict)).toBe(false);
  expect(allowed("target_encode", { ...predict, time: "observed" })).toBe(
    false,
  );
});
