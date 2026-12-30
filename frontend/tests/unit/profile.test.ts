import { expect, test } from "vitest";
import { fmt, pct } from "../../src/features/profiling/report";

test("rare quality findings are distinguishable from zero", () => {
  expect(pct(1 / 2500)).toBe("<0.01%");
  expect(pct(0)).toBe("0%");
  expect(pct(20 / 3)).toBe("6.67%");
});

test("unavailable statistics are distinct from measured zero", () => {
  expect(fmt(null)).toBe("—");
  expect(fmt(undefined)).toBe("—");
  expect(fmt(0)).toBe("0");
});
