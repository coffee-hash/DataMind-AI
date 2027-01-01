import { expect, test } from "vitest";
import { insertColumn, plotData } from "../../src/features/analytics/contracts";

test("schema insertion quotes names and replaces the selection", () => {
  expect(insertColumn("SELECT * FROM dataset", 'a"b', 7, 8)).toEqual({
    value: 'SELECT "a""b" FROM dataset',
    cursor: 13,
  });
});
test("charts preserve nulls and sort temporal results without mutating rows", () => {
  const rows = [
    ["2026-04-01", 7],
    ["2026-01-01", null],
  ];
  const plot = plotData({
    columns: ["time", "total"],
    rows,
    chart: { kind: "line", x: 0, y: 1 },
  });
  expect(plot?.traces[0].y).toEqual([null, 7]);
  expect(rows[0][1]).toBe(7);
});
test("metric charts escape labels and bound visible bars", () => {
  const plot = plotData({
    columns: Array(45).fill("<label>"),
    rows: [Array(45).fill(1)],
    chart: { kind: "metrics", x: 0, y: 0 },
  });
  expect(plot?.limited).toBe(true);
  expect(plot?.traces[0].x[0]).toBe("&lt;label&gt;");
  expect(plot?.traces[0].x.length).toBe(40);
});
