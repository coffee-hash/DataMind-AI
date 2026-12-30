import { useState } from "react";
import { ArrowUp, ArrowDown, Trash2, Plus, Layers } from "lucide-react";
import { Button } from "@/components/ui/button";
import { control } from "@/features/datasets/shared";
import {
  type Config,
  type Step,
  groups,
  titles,
  kFields,
  thresholds,
  create,
  allowed,
} from "./recipe";

type Props = {
  config: Config;
  change: (next: Config) => void;
  columns: string[];
};

export function Setup({ config: c, change, columns }: Props) {
  const predictive = c.mode === "predict";
  const options = columns.map((col) => (
    <option key={col} value={col}>
      {col}
    </option>
  ));
  return (
    <>
      <div className="flex flex-wrap p-1 bg-muted rounded-xl gap-1">
        {(["explore", "predict"] as const).map((mode) => (
          <button
            key={mode}
            aria-pressed={mode === c.mode}
            className={
              "flex-1 min-w-fit py-2 px-3 rounded-lg font-semibold cursor-pointer " +
              (mode === c.mode
                ? "text-accent bg-card shadow-sm"
                : "text-subtle")
            }
            onClick={() => {
              if (mode !== c.mode)
                change({ ...c, mode, steps: [], time: null, group: null });
            }}
          >
            {mode === "explore"
              ? "Exploratory cleaning"
              : "Predictive pipeline"}
          </button>
        ))}
      </div>
      <p className="text-subtle leading-5 my-4">
        {predictive
          ? "Preview training rows only. Validation and test rows use the fitted pipeline and keep their original counts. Balance classes last."
          : "Fit across the full version and export a cleaned copy for exploration. Start predictive work from the original source."}{" "}
        Switching modes starts a fresh draft. Undo restores your steps.
      </p>
      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
        <label className="grid gap-1.5 min-w-0 font-medium">
          {predictive ? "Target column" : "Protect a target (optional)"}
          <select
            className={control}
            value={c.target ?? ""}
            onChange={(e) => change({ ...c, target: e.target.value || null })}
          >
            <option value="">{predictive ? "Select target" : "None"}</option>
            {options}
          </select>
        </label>
        {predictive && (
          <>
            <label className="grid gap-1.5 min-w-0 font-medium">
              Task
              <select
                className={control}
                value={c.task}
                onChange={(e) =>
                  change({ ...c, task: e.target.value as Config["task"] })
                }
              >
                <option value="classification">Classification</option>
                <option value="regression">Regression</option>
              </select>
            </label>
            <label className="grid gap-1.5 min-w-0 font-medium">
              Time order
              <select
                className={control}
                value={c.time ?? ""}
                onChange={(e) =>
                  change({ ...c, time: e.target.value || null, group: null })
                }
              >
                <option value="">Random split</option>
                {options}
              </select>
            </label>
            {!c.time && (
              <label className="grid gap-1.5 min-w-0 font-medium">
                Keep groups together
                <select
                  className={control}
                  value={c.group ?? ""}
                  onChange={(e) =>
                    change({ ...c, group: e.target.value || null })
                  }
                >
                  <option value="">Identical feature rows</option>
                  {options}
                </select>
              </label>
            )}
          </>
        )}
        <label className="grid gap-1.5 min-w-0 font-medium">
          Random seed
          <input
            className={control}
            type="number"
            min="0"
            max="4294967295"
            value={c.seed}
            onChange={(e) => change({ ...c, seed: Number(e.target.value) })}
          />
        </label>
      </div>
    </>
  );
}

function Controls({
  step: s,
  update,
  columns,
}: {
  step: Step;
  update: (p: Partial<Step>) => void;
  columns: string[];
}) {
  const [search, setSearch] = useState("");
  const op = s.op;
  if (op === "label" || (op in groups["Class balance"] && op !== "smote"))
    return null;
  const number = (
    key: "k" | "lower" | "upper" | "threshold",
    label: string,
  ) => (
    <label className="grid gap-1">
      {label}
      <input
        className={control + " w-40"}
        type="number"
        step={key === "k" ? 1 : "any"}
        value={s[key]}
        onChange={(e) => update({ [key]: Number(e.target.value) })}
      />
    </label>
  );
  return (
    <div className="space-y-3 mt-3">
      {op !== "smote" && (
        <details className="rounded-lg border bg-background p-3 text-xs">
          <summary className="cursor-pointer wrap-anywhere font-medium">
            {s.columns.length
              ? s.columns.join(", ")
              : op === "drop_columns"
                ? "Select columns to remove"
                : "All compatible columns"}
          </summary>
          <div className="flex gap-2 flex-wrap items-center my-2">
            <input
              type="search"
              placeholder="Find a column"
              aria-label={"Find columns for " + titles[op]}
              className={control + " flex-1"}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <Button variant="ghost" onClick={() => update({ columns: [] })}>
              Clear
            </Button>
          </div>
          <div className="max-h-44 overflow-auto">
            {Array.from(new Set([...columns, ...s.columns]))
              .filter((c) => c.toLowerCase().includes(search.toLowerCase()))
              .map((col) => (
                <label
                  className="flex gap-2 items-center p-2 hover:bg-muted cursor-pointer wrap-anywhere"
                  key={col}
                >
                  <input
                    type="checkbox"
                    checked={s.columns.includes(col)}
                    onChange={(e) =>
                      update({
                        columns: e.target.checked
                          ? [...s.columns, col]
                          : s.columns.filter((c) => c !== col),
                      })
                    }
                  />
                  {col}
                </label>
              ))}
          </div>
          <p className="text-subtle mt-2">
            Clear to use compatible features at this step, including generated
            columns. Removal needs an explicit selection.
          </p>
        </details>
      )}
      <div className="flex flex-wrap gap-3 text-xs text-subtle">
        {op === "constant" && (
          <label className="grid gap-1">
            Fill value
            <input
              className={control}
              value={s.value}
              onChange={(e) => update({ value: e.target.value })}
            />
          </label>
        )}
        {kFields[op] && number("k", kFields[op])}
        {thresholds[op] && number("threshold", thresholds[op][0])}
        {op === "clip" && (
          <>
            {number("lower", "Lower bound")}
            {number("upper", "Upper bound")}
          </>
        )}
      </div>
    </div>
  );
}

export function Editor({ config, change, columns }: Props) {
  const [op, setOp] = useState("median");
  const steps = config.steps;
  function replace(index: number, patch: Partial<Step>) {
    change({
      ...config,
      steps: steps.map((s, i) => (i === index ? { ...s, ...patch } : s)),
    });
  }
  function move(index: number, delta: number) {
    const list = [...steps];
    list.splice(index + delta, 0, ...list.splice(index, 1));
    change({ ...config, steps: list });
  }
  const eligible = columns.filter(
    (c) => ![config.target, config.group, config.time].includes(c),
  );
  const current = allowed(op, config) ? op : "median";
  return (
    <>
      <div className="flex gap-2 my-4">
        <select
          aria-label="Transformation"
          className={control + " flex-1"}
          value={current}
          onChange={(e) => setOp(e.target.value)}
        >
          {Object.entries(groups).map(([group, items]) => (
            <optgroup key={group} label={group}>
              {Object.entries(items)
                .filter(([id]) => allowed(id, config))
                .map(([id, label]) => (
                  <option value={id} key={id}>
                    {label}
                  </option>
                ))}
            </optgroup>
          ))}
        </select>
        <Button
          disabled={steps.length >= 48}
          onClick={() =>
            change({ ...config, steps: [...steps, create(current)] })
          }
        >
          <Plus />
          Add step
        </Button>
      </div>
      {!steps.length && (
        <div className="border border-dashed rounded-xl text-center text-subtle p-7">
          <Layers className="mx-auto mb-2 text-accent" />
          Add a step or generate a recommended pipeline.
        </div>
      )}
      <ol className="space-y-3">
        {steps.map((s, i) => (
          <li
            key={i + "-" + s.op}
            className={
              "rounded-xl p-4 border " +
              (s.enabled ? "bg-muted/40" : "text-subtle")
            }
          >
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs rounded-md bg-accent/10 text-accent px-2 py-1 font-semibold">
                {i + 1}
              </span>
              <label className="font-semibold flex gap-2 items-center flex-1">
                <input
                  type="checkbox"
                  className="accent-primary"
                  checked={s.enabled}
                  onChange={(e) => replace(i, { enabled: e.target.checked })}
                />
                {titles[s.op]}
              </label>
              <div className="flex gap-1">
                {[-1, 1].map((d) => (
                  <Button
                    className="size-8"
                    size="icon"
                    key={d}
                    variant="ghost"
                    aria-label={
                      "Move step " + (i + 1) + (d === 1 ? " down" : " up")
                    }
                    disabled={!steps[i + d]}
                    onClick={() => move(i, d)}
                  >
                    {d === 1 ? <ArrowDown /> : <ArrowUp />}
                  </Button>
                ))}
                <Button
                  className="size-8"
                  size="icon"
                  variant="ghost"
                  aria-label={"Remove step " + (i + 1)}
                  onClick={() =>
                    change({
                      ...config,
                      steps: steps.filter((_, j) => i !== j),
                    })
                  }
                >
                  <Trash2 />
                </Button>
              </div>
            </div>
            {s.enabled &&
              (!allowed(s.op, config) ? (
                <p className="text-danger mt-2">
                  Disable this step or change mode, task or split.
                </p>
              ) : (
                <Controls
                  columns={eligible}
                  step={s}
                  update={(patch) => replace(i, patch)}
                />
              ))}
          </li>
        ))}
      </ol>
    </>
  );
}
