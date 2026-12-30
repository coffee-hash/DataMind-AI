import { expect, test } from "vitest";
import { figure } from "../../src/features/exploration/figure";
import { initial, type Stat } from "../../src/features/exploration/schema";

const stats: Stat[] = ["measure", "units", "cohort"].map((name, i) => ({
  name,
  kind: i < 2 ? "numeric" : "category",
  n: 25,
  missing: 0,
  unique: i < 2 ? 25 : 3,
}));
test("chart defaults use available measures and low-cardinality categories", () => {
  expect(initial("bar", stats).x).toEqual("cohort");
  expect(initial("scatter", stats)).toMatchObject({ x: "measure", y: "units" });
  expect(initial("pair", stats).columns).toEqual(["measure", "units"]);
});
test("pair plot uses a plot for every combination without markup from headers", () => {
  const graph = figure(
    {
      config: initial("pair", stats),
      series: [
        { name: "<b>text</b>", x: [1, 2] },
        { name: "num", x: [3, 4] },
      ],
      rows: 2,
      notes: [],
    },
    "black",
    "gray",
    "white",
  );
  expect(graph.traces.length).toBe(4);
  expect(JSON.stringify(graph)).not.toContain("<b>");
});
