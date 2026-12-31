import { test, expect } from "vitest";
import {
  layer,
  reorder,
  networkPlan,
} from "../../src/features/training/network";

test("reordering moves complete layer settings without mutating previous state", () => {
  const layers = [
    layer(32),
    { ...layer(16), activation: "Tanh", dropout: 0.2, batch_norm: true },
  ];
  const moved = reorder(layers, 1, 0);
  expect(moved[0]).toEqual(layers[1]);
  expect(layers[0].units).toBe(32);
  expect(reorder(layers, 0, -1)).toEqual(layers);
});
test("network settings serialize numeric values and layer order", () => {
  const data = new FormData();
  data.set("layers", JSON.stringify([layer(8)]));
  data.set("epochs", "10");
  data.set("lr", ".001");
  data.set("architecture", "ANN");
  expect(networkPlan(data)).toMatchObject({
    epochs: 10,
    lr: 0.001,
    layers: [layer(8)],
    architecture: "ANN",
  });
});
