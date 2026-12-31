export type Layer = {
  units: number;
  activation: string;
  batch_norm: boolean;
  dropout: number;
};
export function layer(units = 32): Layer {
  return { units, activation: "ReLU", batch_norm: false, dropout: 0 };
}
export function reorder(layers: Layer[], i: number, to: number) {
  const copy = [...layers];
  if (i < 0 || i >= copy.length || to < 0 || to >= copy.length) return copy;
  const [value] = copy.splice(i, 1);
  copy.splice(to, 0, value);
  return copy;
}
export function networkPlan(values: FormData) {
  const params = Object.fromEntries(
    ["lr", "epochs", "batch", "decay", "patience", "validation", "window"]
      .filter((name) => values.has(name))
      .map((name) => [name, Number(values.get(name))]),
  );
  return {
    ...params,
    ...Object.fromEntries(
      [
        "architecture",
        "output",
        "loss",
        "optimizer",
        "device",
        "scheduler",
      ].map((key) => [key, values.get(key)]),
    ),
    layers: JSON.parse(String(values.get("layers"))) as Layer[],
  };
}
