import { useMemo, type ReactNode } from "react";
import { useMutation } from "@tanstack/react-query";
import { Plus, X, ChartColumn, Bookmark } from "lucide-react";
import { api } from "@/lib/api/client";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/primitives";
import { control, Failure } from "@/features/datasets/shared";
import {
  filters,
  kinds,
  aggregations,
  periods,
  matrix,
  grouped,
  points,
  initial,
  card,
  type Filter,
  type Stat,
  type Chart,
} from "./schema";
import { ChartCard } from "./chart";

export function Select({
  label,
  value,
  options,
  onChange,
  empty,
}: {
  label: string;
  value: string | null;
  options: string[] | Record<string, string>;
  onChange: (v: string) => void;
  empty?: string;
}) {
  const items = Array.isArray(options)
    ? options.map((v) => [v, v])
    : Object.entries(options);
  return (
    <label className="grid gap-1.5 font-medium text-sm min-w-0">
      {label}
      <select
        aria-label={label}
        className={control + " w-full"}
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value)}
      >
        {empty && <option value="">{empty}</option>}
        {items.map(([key, name]) => (
          <option key={key} value={key}>
            {name}
          </option>
        ))}
      </select>
    </label>
  );
}
export function Filters({
  names,
  value,
  change,
  children,
}: {
  names: string[];
  value: Filter[];
  change: (v: Filter[]) => void;
  children?: ReactNode;
}) {
  function patch(i: number, part: Partial<Filter>) {
    change(value.map((v, j) => (i === j ? { ...v, ...part } : v)));
  }
  return (
    <div className="space-y-3">
      {value.map((rule, i) => (
        <div key={i} className="flex flex-wrap items-end gap-2">
          <div className="flex-1 min-w-28">
            <Select
              label="Filter column"
              value={rule.column}
              options={names}
              onChange={(column) => patch(i, { column })}
            />
          </div>
          <div className="flex-1 min-w-32">
            <Select
              label="Condition"
              value={rule.op}
              options={filters}
              onChange={(op) => patch(i, { op: op as Filter["op"] })}
            />
          </div>
          {!["missing", "present"].includes(rule.op) && (
            <label className="grid gap-1.5 min-w-28 flex-1 text-sm font-medium">
              Filter value
              <input
                className={control}
                value={rule.value}
                maxLength={255}
                onChange={(e) => patch(i, { value: e.target.value })}
              />
            </label>
          )}
          <Button
            variant="ghost"
            size="icon"
            aria-label={"Remove filter " + (i + 1)}
            onClick={() => change(value.filter((_, j) => j !== i))}
          >
            <X />
          </Button>
        </div>
      ))}
      <div className="flex flex-wrap gap-2 items-center">
        <Button
          variant="outline"
          disabled={value.length === 6}
          onClick={() =>
            change([...value, { column: names[0], op: "equals", value: "" }])
          }
        >
          <Plus />
          Add filter
        </Button>
        {children}
      </div>
    </div>
  );
}

export function Builder({
  stats,
  root,
  global,
  save,
  busy,
  draft,
  setDraft,
}: {
  stats: Stat[];
  root: string;
  global: Filter[];
  save: (c: Chart) => void;
  busy: boolean;
  draft: Chart | null;
  setDraft: (config: Chart) => void;
}) {
  const c = useMemo(
    () =>
      draft ??
      initial(
        stats.some((s) => s.kind === "numeric") ? "histogram" : "bar",
        stats,
      ),
    [draft, stats],
  );
  const preview = useMutation({
    mutationFn: (chart: Chart) =>
      api(root + "/preview", card, "POST", { chart, filters: global }),
  });
  function update(change: Partial<Chart>) {
    setDraft({ ...c, ...change });
    preview.reset();
  }
  const names = stats.map((s) => s.name);
  const nums = stats.filter((s) => s.kind === "numeric").map((s) => s.name);
  const multiple = matrix.includes(c.kind),
    group = grouped.includes(c.kind);
  const y = points.includes(c.kind) || (group && c.aggregation !== "count");
  const max = c.kind === "pair" ? 4 : c.kind === "missing" ? 24 : 16;
  const shown =
    preview.data && preview.variables === c ? preview.data : undefined;
  return (
    <div className="grid gap-5 lg:grid-cols-[340px_minmax(0,1fr)] items-start">
      <Card className="space-y-4">
        <h2 className="font-semibold">Chart builder</h2>
        <Select
          label="Chart type"
          value={c.kind}
          options={kinds}
          onChange={(v) => update(initial(v as Chart["kind"], stats))}
        />
        <label className="grid gap-1.5 text-sm font-medium">
          Chart title
          <input
            maxLength={120}
            value={c.title}
            className={control}
            placeholder="Automatic title"
            onChange={(e) => update({ title: e.target.value })}
          />
        </label>
        {multiple ? (
          <fieldset className="text-sm space-y-2">
            <legend className="font-medium">Columns · up to {max}</legend>
            <div className="max-h-44 overflow-auto">
              {(c.kind === "missing" ? names : nums).map((col) => (
                <label
                  key={col}
                  className="flex gap-2 p-1 cursor-pointer wrap-anywhere"
                >
                  <input
                    type="checkbox"
                    checked={c.columns.includes(col)}
                    disabled={
                      c.columns.length >= max && !c.columns.includes(col)
                    }
                    onChange={(e) =>
                      update({
                        columns: e.target.checked
                          ? [...c.columns, col]
                          : c.columns.filter((v) => v !== col),
                      })
                    }
                  />
                  {col}
                </label>
              ))}
            </div>
            {c.kind === "heatmap" && (
              <Select
                label="Correlation"
                value={c.method}
                options={{ pearson: "Pearson", spearman: "Spearman" }}
                onChange={(v) => update({ method: v as Chart["method"] })}
              />
            )}
          </fieldset>
        ) : (
          <>
            <Select
              label={
                ["violin", "box"].includes(c.kind)
                  ? "Numeric measure"
                  : "X-axis"
              }
              value={c.x}
              empty="Choose a column"
              options={group ? names : nums}
              onChange={(x) =>
                update({ x: x || null, color: c.color === x ? null : c.color })
              }
            />
            {group && (
              <>
                <Select
                  label="Aggregation"
                  value={c.aggregation}
                  options={aggregations}
                  onChange={(v) =>
                    update({
                      aggregation: v as Chart["aggregation"],
                      y: v === "count" ? null : (c.y ?? nums[0] ?? null),
                    })
                  }
                />
                <Select
                  label="Time interval"
                  value={c.period}
                  options={periods}
                  onChange={(v) => update({ period: v as Chart["period"] })}
                />
              </>
            )}
            {y && (
              <Select
                label="Y-axis"
                value={c.y}
                empty="Choose a measure"
                options={nums}
                onChange={(v) => update({ y: v || null })}
              />
            )}
            {c.kind === "bubble" && (
              <Select
                label="Bubble size"
                value={c.size}
                options={nums}
                empty="Choose a measure"
                onChange={(v) => update({ size: v || null })}
              />
            )}
            {c.kind !== "pie" && (
              <Select
                label="Color grouping"
                value={c.color}
                options={names.filter((n) => n !== c.x)}
                empty="None"
                onChange={(v) => update({ color: v || null })}
              />
            )}
          </>
        )}
        <div className="grid grid-cols-2 gap-3">
          {(["width", "height"] as const).map((d) => (
            <label
              key={d}
              className="grid gap-1 text-sm font-medium capitalize"
            >
              {d} (px)
              <input
                type="number"
                value={c[d]}
                min={d === "width" ? 300 : 240}
                max={d === "width" ? 1600 : 900}
                className={control}
                onChange={(e) => update({ [d]: Number(e.target.value) })}
              />
            </label>
          ))}
        </div>
        <p className="text-xs text-subtle">
          Width adapts to the card. PNG uses the specified dimensions.
        </p>
        <details>
          <summary className="cursor-pointer text-sm font-medium mb-3">
            Chart filters ({c.filters.length})
          </summary>
          <Filters
            names={names}
            value={c.filters}
            change={(filters) => update({ filters })}
          />
        </details>
        <Button
          className="w-full"
          disabled={
            preview.isPending ||
            (!multiple && !c.x) ||
            (multiple && c.columns.length < (c.kind === "missing" ? 1 : 2)) ||
            (y && !c.y)
          }
          onClick={() => preview.mutate(c)}
        >
          <ChartColumn />
          {preview.isPending ? "Computing…" : "Preview chart"}
        </Button>
        <Failure error={preview.error} />
      </Card>
      {shown ? (
        <ChartCard plot={shown}>
          <Button disabled={busy} onClick={() => save(c)}>
            <Bookmark />
            Save chart
          </Button>
        </ChartCard>
      ) : (
        <Card className="text-center text-subtle py-16 text-sm">
          <ChartColumn className="mx-auto text-accent mb-4" size={30} />
          Choose columns and preview the chart to save it to this version.
        </Card>
      )}
    </div>
  );
}
