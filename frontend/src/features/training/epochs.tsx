import type { Epoch } from "./job";
import { Plot } from "./plots";
import { Card } from "@/components/ui/primitives";
import { fmt } from "./metrics";
export function Epochs({ rows, max }: { rows: Epoch[]; max: number }) {
  const last = rows[rows.length - 1];
  const trace = (key: keyof Epoch, name: string) => ({
    name,
    type: "scatter",
    mode: "lines+markers",
    x: rows.map((r) => r.epoch),
    y: rows.map((r) => r[key]),
  });
  return (
    <section className="space-y-4 min-w-0">
      <Card className="space-y-3">
        <h2 className="font-semibold">Epoch history · {last.phase}</h2>
        <div className="flex flex-wrap justify-between text-sm">
          <span>
            Epoch {last.epoch} / {max}
          </span>
          <span>
            {last.inputs} inputs · {last.outputs} outputs ·{" "}
            {last.device.toUpperCase()}
          </span>
        </div>
        <progress
          aria-label="Epoch progress"
          max={max}
          value={last.epoch}
          className="w-full h-2"
        />
        <p className="text-sm text-accent">
          {last.stopped ? "Early stopping triggered · " : ""}Best epoch{" "}
          {last.best} · validation loss {fmt(rows[last.best - 1]?.validation)}
        </p>
        <p className="text-xs text-subtle">
          Shows the current fit. Loss for numeric targets uses
          training-standardized values. Compare models using the outer
          validation scores.
        </p>
      </Card>
      <Plot
        title="Training and validation loss"
        x="Epoch"
        y="Loss"
        traces={[trace("train", "Training"), trace("validation", "Validation")]}
      />
      {last.accuracy !== undefined && (
        <Plot
          title="Classification accuracy"
          x="Epoch"
          y="Accuracy"
          traces={[
            trace("accuracy", "Training"),
            trace("val_accuracy", "Validation"),
          ]}
        />
      )}
      <Plot
        title="Learning rate"
        x="Epoch"
        y="Rate"
        traces={[trace("rate", "Learning rate")]}
      />
    </section>
  );
}
