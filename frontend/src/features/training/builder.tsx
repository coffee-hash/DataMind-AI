import { useState } from "react";
import { ArrowLeft, ArrowRight, Plus, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { control } from "@/features/datasets/shared";
import { layer, reorder, type Layer } from "./network";
const field = control + " mt-1 block w-full";
const grid = "grid grid-cols-2 gap-3";
function Choice({
  name,
  label,
  items,
}: {
  name: string;
  label: string;
  items: string[];
}) {
  return (
    <label>
      {label}
      <select name={name} className={field}>
        {items.map((value) => (
          <option key={value}>{value}</option>
        ))}
      </select>
    </label>
  );
}
function dots(n: number) {
  const count = Math.min(n, 5);
  return Array.from(
    { length: count },
    (_, i) => 54 + (i - (count - 1) / 2) * 19,
  );
}
function Diagram({
  layers,
  selected,
  select,
  output,
}: {
  layers: Layer[];
  selected: number;
  select: (i: number) => void;
  output: number;
}) {
  const widths = [3, ...layers.map((l) => l.units), output];
  return (
    <div className="overflow-auto rounded-xl border bg-blue-500/5 p-2">
      <div className="mx-auto" style={{ width: widths.length * 80 }}>
        <svg
          width="100%"
          height="114"
          aria-label="Network connections"
          role="img"
        >
          {widths
            .slice(1)
            .map((width, i) =>
              dots(widths[i]).map((a, j) =>
                dots(width).map((b, k) => (
                  <line
                    key={i + "-" + j + "-" + k}
                    x1={40 + 80 * i}
                    y1={a}
                    x2={120 + 80 * i}
                    y2={b}
                    stroke="currentColor"
                    opacity=".14"
                  />
                )),
              ),
            )}
          {widths.map((width, i) => (
            <g
              key={i}
              className={i === selected + 1 ? "text-accent" : "text-subtle"}
            >
              {dots(width).map((y, j) => (
                <circle
                  key={j}
                  cx={40 + 80 * i}
                  cy={y}
                  r={i === selected + 1 ? 7 : 5}
                  fill="currentColor"
                />
              ))}
            </g>
          ))}
        </svg>
        <div className="flex text-center text-xs items-center">
          <span className="w-20">
            Input
            <br />
            Auto
          </span>
          {layers.map((l, i) => (
            <button
              type="button"
              key={i}
              className={
                "w-20 rounded-lg p-1 " +
                (i === selected ? "bg-primary text-white" : "hover:bg-muted")
              }
              onClick={() => select(i)}
              aria-pressed={i === selected}
              aria-label={"Edit layer " + (i + 1)}
            >
              Layer {i + 1}
              <br />
              {l.units} units
            </button>
          ))}
          <span className="w-20">
            Output
            <br />
            {output || "Auto"}
          </span>
        </div>
      </div>
    </div>
  );
}
export function Builder({ task, classes }: { task: string; classes?: number }) {
  const forecast = task === "forecast",
    classify = task === "binary" || task === "multiclass";
  const [layers, update] = useState<Layer[]>(() =>
    forecast ? [layer()] : [layer(32), layer(16)],
  );
  const [selected, select] = useState(0);
  const [output, setOutput] = useState(
    task === "binary" ? "sigmoid" : classify ? "softmax" : "linear",
  );
  const current = layers[selected];
  const architecture = forecast ? "LSTM" : layers.length === 1 ? "ANN" : "MLP";
  const outputs = output === "softmax" ? (classes ?? 0) : 1;
  const patch = (changes: Partial<Layer>) =>
    update(layers.map((v, i) => (i === selected ? { ...v, ...changes } : v)));
  const move = (to: number) => {
    update(reorder(layers, selected, to));
    select(to);
  };
  const params: [string, string, number, number, number, number][] = [
    ["Learning rate", "lr", 0.001, 0.000001, 1, 0.000001],
    ["Epochs", "epochs", 30, 1, 200, 1],
    ["Batch size", "batch", 32, 2, 512, 1],
    ["Weight decay", "decay", 0, 0, 1, 0.000001],
    ["Patience (epochs)", "patience", 6, 1, 200, 1],
    ["Validation (%)", "validation", 20, 10, 40, 1],
  ];
  if (forecast) params.push(["Lookback steps", "window", 8, 2, 128, 1]);
  return (
    <div className="space-y-4 text-sm border-t pt-5">
      <div className="flex items-center justify-between">
        <h2 className="font-semibold text-base">05 · Network builder</h2>
        <span className="text-accent font-semibold">{architecture}</span>
      </div>
      <input type="hidden" name="architecture" value={architecture} />
      <input type="hidden" name="layers" value={JSON.stringify(layers)} />
      <p className="text-subtle">
        {forecast
          ? "Stack recurrent LSTM layers. Each forecast uses only prior observations and predictions."
          : "One hidden layer builds a feedforward ANN. Add layers for a deeper MLP."}{" "}
        Select a layer below to edit it. Dots illustrate up to five units per
        layer.
      </p>
      <Diagram
        layers={layers}
        selected={selected}
        select={select}
        output={outputs}
      />
      <div className="flex flex-wrap gap-1">
        <Button
          type="button"
          variant="outline"
          disabled={layers.length >= 8}
          onClick={() => {
            update([...layers, layer(16)]);
            select(layers.length);
          }}
        >
          <Plus />
          Add layer
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="icon"
          aria-label="Move layer earlier"
          disabled={selected === 0}
          onClick={() => move(selected - 1)}
        >
          <ArrowLeft />
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="icon"
          aria-label="Move layer later"
          disabled={selected === layers.length - 1}
          onClick={() => move(selected + 1)}
        >
          <ArrowRight />
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="icon"
          aria-label="Remove layer"
          disabled={layers.length === 1}
          onClick={() => {
            update(layers.filter((_, i) => i !== selected));
            select(Math.max(0, selected - 1));
          }}
        >
          <Trash2 />
        </Button>
      </div>
      <fieldset className="rounded-xl border p-4">
        <legend className="px-2 font-semibold">
          Hidden layer {selected + 1}
        </legend>
        <div className={grid}>
          <label>
            Neurons
            <input
              className={field}
              required
              type="number"
              min={1}
              max={512}
              value={current.units || ""}
              onChange={(e) => patch({ units: Number(e.target.value) })}
              onBlur={() =>
                patch({
                  units: Math.max(1, Math.min(512, Math.round(current.units))),
                })
              }
            />
          </label>
          <label>
            Activation
            <select
              className={field}
              value={current.activation}
              onChange={(e) => patch({ activation: e.target.value })}
            >
              {["ReLU", "LeakyReLU", "Sigmoid", "Tanh", "GELU"].map((a) => (
                <option key={a}>{a}</option>
              ))}
            </select>
          </label>
          <label>
            Dropout · {Math.round(current.dropout * 100)}%
            <input
              type="range"
              min="0"
              max=".9"
              step=".05"
              className="block mt-3 w-full"
              value={current.dropout}
              onChange={(e) => patch({ dropout: Number(e.target.value) })}
            />
          </label>
          <label className="self-center">
            <input
              type="checkbox"
              checked={current.batch_norm}
              onChange={(e) => patch({ batch_norm: e.target.checked })}
            />{" "}
            Batch normalization
          </label>
        </div>
      </fieldset>
      <div className={grid}>
        <label>
          Output activation
          <select
            className={field}
            name="output"
            value={output}
            onChange={(e) => setOutput(e.target.value)}
          >
            {(task === "binary" ? ["sigmoid", "softmax"] : [output]).map(
              (v) => (
                <option key={v}>{v}</option>
              ),
            )}
          </select>
        </label>
        {classify ? (
          <div>
            Loss
            <input type="hidden" name="loss" value="auto" />
            <p className="mt-3">
              {output === "sigmoid" ? "Binary cross-entropy" : "Cross-entropy"}
            </p>
          </div>
        ) : (
          <Choice name="loss" label="Loss" items={["mse", "mae", "huber"]} />
        )}
        <Choice
          name="optimizer"
          label="Optimizer"
          items={["Adam", "AdamW", "SGD", "RMSprop"]}
        />
        <Choice
          name="scheduler"
          label="Learning rate scheduler"
          items={["plateau", "cosine", "step", "constant"]}
        />
        {params.map(([label, name, value, min, max, step]) => (
          <label key={name}>
            {label}
            <input
              type="number"
              required
              className={field}
              name={name}
              defaultValue={value}
              min={min}
              max={max}
              step={step}
            />
          </label>
        ))}
        <Choice name="device" label="Device" items={["cpu", "auto"]} />
      </div>
      <p className="text-xs text-subtle">
        Auto uses CUDA when available. Validation reserves rows inside each
        training fold for early stopping. Outer folds score the best checkpoint.
      </p>
    </div>
  );
}
