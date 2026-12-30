import { useState } from "react";
import { ChartColumn, Search } from "lucide-react";
import { Card, Table } from "@/components/ui/primitives";
import { control } from "@/features/datasets/shared";
import { Histogram } from "./histogram";
import { fmt, pct, type Report, type Column } from "./report";

function semantic(c: Column, data: Report) {
  return (
    c.semantic +
    (c.inferred &&
    data.sample_size < data.rows &&
    c.semantic.endsWith("-like text")
      ? " (sampled)"
      : "")
  );
}

function Frequencies({ column: c }: { column: Column }) {
  return (
    <div className="space-y-3 mt-4">
      {c.frequencies.map(({ value, count }, i) => (
        <div
          key={i}
          className="grid grid-cols-[minmax(0,1fr)_1fr_auto] gap-3 items-center text-sm"
        >
          <span
            title={JSON.stringify(value)}
            className="truncate whitespace-pre"
          >
            {value || '""'}
          </span>
          <div className="rounded-full bg-muted h-2">
            <div
              className="h-full bg-accent rounded-full"
              style={{ width: (100 * count) / c.valid + "%" }}
            />
          </div>
          <span className="tabular-nums text-subtle">{fmt(count)}</span>
        </div>
      ))}
    </div>
  );
}

export function Distribution({
  data,
  selected,
  choose,
}: {
  data: Report;
  selected: number;
  choose: (index: number) => void;
}) {
  const c = data.columns[selected];
  const n = c.numbers;
  const stats = {
    Minimum: c.minimum,
    Maximum: c.maximum,
    Mean: fmt(n?.mean),
    Median: fmt(n?.median),
    Q1: fmt(n?.q1),
    Q3: fmt(n?.q3),
    "Std. deviation": fmt(n?.std),
    Variance: fmt(n?.variance),
    Skewness: fmt(n?.skewness),
    "Excess kurtosis": fmt(n?.kurtosis),
    Mode: c.mode,
    "Values tied for mode": fmt(c.mode_ties),
    "Distinct values": fmt(c.distinct),
    "Seen once": fmt(c.singletons),
    Missing: fmt(c.missing),
    Cardinality: c.cardinality == null ? null : pct(100 * c.cardinality),
  };
  return (
    <Card className="min-w-0" id="distribution">
      <div className="flex flex-wrap gap-3 items-center justify-between">
        <h2 className="font-semibold flex items-center gap-2">
          <ChartColumn size={18} className="text-accent" />
          Distribution
        </h2>
        <select
          className={control + " w-48"}
          aria-label="Distribution column"
          value={selected}
          onChange={(e) => choose(Number(e.target.value))}
        >
          {data.columns.map((col) => (
            <option key={col.index} value={col.index}>
              {col.name}
            </option>
          ))}
        </select>
      </div>
      <p className="text-xs text-subtle mt-2 wrap-anywhere">
        {c.dtype} · {semantic(c, data)} · {fmt(c.valid)} observed
      </p>
      {!c.valid ? (
        <p className="my-8 text-sm text-subtle">No observed values.</p>
      ) : n ? (
        <Histogram bins={n.histogram} key={c.index} />
      ) : (
        <Frequencies column={c} />
      )}
      {n && (
        <details className="mt-2 text-xs text-subtle">
          <summary className="cursor-pointer">Most frequent values</summary>
          <Frequencies column={c} />
        </details>
      )}
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer font-medium text-accent">
          Column statistics
        </summary>
        <dl className="grid grid-cols-2 gap-3 mt-4">
          {Object.entries(stats).map(([name, value]) => (
            <div key={name}>
              <dt className="text-xs text-subtle">{name}</dt>
              <dd className="font-medium wrap-anywhere whitespace-pre-wrap">
                {value == null ? "—" : value === "" ? '""' : value}
              </dd>
            </div>
          ))}
        </dl>
      </details>
      <p className="text-xs text-subtle mt-3">
        Up to 8 frequent values. Labels are limited to 120 characters.
      </p>
    </Card>
  );
}

export function Columns({
  data,
  inspect,
}: {
  data: Report;
  inspect: (i: number) => void;
}) {
  const [filter, setFilter] = useState("");
  const cols = data.columns.filter((c) =>
    c.name.toLowerCase().includes(filter.toLowerCase()),
  );
  return (
    <Card className="min-w-0 p-0 overflow-hidden" id="columns">
      <div className="flex items-center justify-between flex-wrap p-5 gap-4">
        <div>
          <h2 className="font-semibold">Column statistics</h2>
          <p className="text-xs text-subtle mt-1">
            Select a column to inspect its distribution. Cardinality is distinct
            values divided by observed values. A dash means unavailable.
          </p>
        </div>
        <label className="relative max-w-full">
          <Search className="absolute top-3 left-3 text-subtle" size={16} />
          <input
            type="search"
            className={control + " pl-9"}
            placeholder="Find a column"
            aria-label="Find a column"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          />
        </label>
      </div>
      {!cols.length ? (
        <p className="p-5 text-sm">No columns match your search.</p>
      ) : (
        <div className="max-h-[480px] overflow-auto">
          <Table aria-label="Column statistics">
            <thead className="whitespace-nowrap bg-muted">
              <tr>
                {[
                  "Column",
                  "Data type",
                  "Semantic type",
                  "Missing",
                  "Distinct",
                  "Cardinality",
                  "Min",
                  "Max",
                  "Mean",
                  "Median",
                  "Mode",
                  "Std. dev.",
                  "Variance",
                  "Q1",
                  "Q3",
                  "Skewness",
                  "Excess kurtosis",
                ].map((key) => (
                  <th key={key}>{key}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {cols.map((c) => {
                const n = c.numbers;
                return (
                  <tr key={c.index} className="whitespace-nowrap tabular-nums">
                    <td className="sticky left-0 bg-card">
                      <button
                        className="block text-accent font-medium cursor-pointer max-w-40 truncate"
                        title={c.name}
                        onClick={() => inspect(c.index)}
                      >
                        {c.name}
                      </button>
                    </td>
                    {[
                      c.dtype,
                      semantic(c, data),
                      fmt(c.missing),
                      fmt(c.distinct),
                      c.cardinality === null ? null : pct(100 * c.cardinality),
                      c.minimum,
                      c.maximum,
                      fmt(n?.mean),
                      fmt(n?.median),
                      c.mode,
                      fmt(n?.std),
                      fmt(n?.variance),
                      fmt(n?.q1),
                      fmt(n?.q3),
                      fmt(n?.skewness),
                      fmt(n?.kurtosis),
                    ].map((v, i) => (
                      <td
                        key={i}
                        className="max-w-52 truncate"
                        title={v ?? undefined}
                      >
                        {v == null ? "—" : v === "" ? '""' : v}
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </Table>
        </div>
      )}
    </Card>
  );
}

export function Missing({
  data,
  inspect,
}: {
  data: Report;
  inspect: (i: number) => void;
}) {
  const cols = data.columns
    .filter((c) => c.missing)
    .sort((a, b) => b.missing - a.missing);
  return (
    <Card className="min-w-0">
      <h2 className="font-semibold">Missing values</h2>
      <p className="text-sm text-subtle mt-2">
        {fmt(cols.length)} of {data.width} columns have gaps
      </p>
      <div className="max-h-64 overflow-auto mt-5 space-y-4">
        {cols.map((c) => (
          <button
            key={c.index}
            className="block text-left w-full cursor-pointer text-sm hover:text-accent"
            onClick={() => inspect(c.index)}
          >
            <span className="flex justify-between gap-4 mb-2">
              <span className="truncate font-medium">{c.name}</span>
              <span className="shrink-0 tabular-nums">
                {fmt(c.missing)} · {pct((100 * c.missing) / data.rows)}
              </span>
            </span>
            <span className="block rounded-full bg-muted h-2">
              <span
                style={{ width: (100 * c.missing) / data.rows + "%" }}
                className="block bg-amber-500 rounded-full h-full min-w-px"
              />
            </span>
          </button>
        ))}
        {!cols.length && (
          <div className="rounded-xl bg-muted p-5 text-sm">
            All {fmt(data.rows * data.width)} cells are populated.
          </div>
        )}
      </div>
    </Card>
  );
}

export function Outliers({
  data,
  inspect,
}: {
  data: Report;
  inspect: (i: number) => void;
}) {
  const cols = data.columns
    .filter((c) => c.numbers?.outliers != null)
    .sort((a, b) => b.numbers!.outliers! - a.numbers!.outliers!);
  return (
    <Card className="min-w-0">
      <h2 className="font-semibold">Potential outliers</h2>
      <p className="text-sm text-subtle mt-2">
        Outside the 1.5 × IQR fences. Verify unusual values in context.
      </p>
      <div className="max-h-64 overflow-auto mt-4">
        {cols.length ? (
          <Table>
            <thead>
              <tr>
                {["Column", "Lower", "Upper", "Outside"].map((h) => (
                  <th key={h}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {cols.map((c) => (
                <tr key={c.index}>
                  <td>
                    <button
                      className="cursor-pointer text-accent wrap-anywhere"
                      onClick={() => inspect(c.index)}
                    >
                      {c.name}
                    </button>
                  </td>
                  <td>{fmt(c.numbers!.lower)}</td>
                  <td>{fmt(c.numbers!.upper)}</td>
                  <td>{fmt(c.numbers!.outliers)}</td>
                </tr>
              ))}
            </tbody>
          </Table>
        ) : (
          <p className="text-sm">
            Requires at least four values in a varying numeric column.
          </p>
        )}
      </div>
    </Card>
  );
}
