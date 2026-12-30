import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { Button } from "@/components/ui/button";
import { Card, Table } from "@/components/ui/primitives";
import { Failure } from "@/features/datasets/shared";
import { fmt, methods, hypothesis, type Filter, type Stat } from "./schema";
import { Select } from "./controls";

export function Statistics({ stats }: { stats: Stat[] }) {
  return (
    <Card className="p-0 overflow-hidden">
      <h2 className="font-semibold px-5 pt-5">Descriptive statistics</h2>
      <p className="text-sm text-subtle p-5 pt-2">
        All matching rows. Quantiles use observed numeric values with linear
        interpolation. The standard deviation uses n − 1. A dash indicates an
        unavailable measure.
      </p>
      <Table aria-label="Column summaries">
        <thead className="bg-muted">
          <tr>
            {[
              "Column",
              "Type",
              "Observed",
              "Missing",
              "Distinct",
              "Mode",
              "Frequency",
              "Mean",
              "Std. dev.",
              "Min",
              "P05",
              "Q1",
              "Median",
              "Q3",
              "P95",
              "Max",
            ].map((v) => (
              <th key={v} className="whitespace-nowrap">
                {v}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {stats.map((s) => (
            <tr key={s.name} className="whitespace-nowrap">
              <td
                className="sticky left-0 bg-card font-medium truncate max-w-48"
                title={s.name}
              >
                {s.name}
              </td>
              {[
                s.kind,
                fmt(s.n),
                fmt(s.missing),
                fmt(s.unique),
                s.mode,
                fmt(s.frequency),
                fmt(s.mean),
                fmt(s.std),
                ...(s.quantiles?.map(fmt) ?? [
                  s.start,
                  null,
                  null,
                  null,
                  null,
                  null,
                  s.end,
                ]),
              ].map((v, i) => (
                <td
                  className="max-w-48 truncate tabular-nums"
                  key={i}
                  title={v ?? undefined}
                >
                  {v ?? "—"}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </Table>
    </Card>
  );
}

export function Hypotheses({
  root,
  global,
  stats,
}: {
  root: string;
  global: Filter[];
  stats: Stat[];
}) {
  const nums = stats.filter((s) => s.kind === "numeric").map((s) => s.name);
  const names = stats.map((s) => s.name);
  const [method, setMethod] = useState<keyof typeof methods>("welch");
  const [x, setX] = useState(nums[0] ?? "");
  const [y, setY] = useState("");
  const normal = method === "normaltest" || method === "shapiro";
  const chi = method === "chi2";
  const run = useMutation({
    mutationFn: () =>
      api(root + "/test", hypothesis, "POST", {
        method,
        x,
        y: normal ? null : y,
        filters: global,
      }),
  });
  const r = run.data;
  return (
    <div className="grid lg:grid-cols-[320px_minmax(0,1fr)] gap-5 items-start">
      <Card className="space-y-4">
        <h2 className="font-semibold">Hypothesis testing</h2>
        <Select
          label="Statistical test"
          value={method}
          options={methods}
          onChange={(v) => {
            setMethod(v as keyof typeof methods);
            setX((v === "chi2" ? names : nums)[0] ?? "");
            setY("");
            run.reset();
          }}
        />
        <Select
          label={chi ? "First category" : "Numeric response"}
          options={chi ? names : nums}
          value={x}
          empty="Choose a column"
          onChange={(v) => {
            setX(v);
            setY("");
            run.reset();
          }}
        />
        {!normal && (
          <Select
            label={chi ? "Second category" : "Group column"}
            value={y}
            options={names.filter((n) => n !== x)}
            empty="Choose groups"
            onChange={(v) => {
              setY(v);
              run.reset();
            }}
          />
        )}
        <p className="text-xs text-subtle">
          {normal
            ? "Tests the null hypothesis of normality."
            : chi
              ? "Tests independence between two categorical variables."
              : "Tests equal means across " +
                (method === "welch"
                  ? "two independent groups."
                  : "two or more independent groups.")}
        </p>
        <Button
          disabled={!x || (!normal && !y) || run.isPending}
          onClick={() => run.mutate()}
        >
          {run.isPending ? "Testing…" : "Run test"}
        </Button>
        <Failure error={run.error} />
      </Card>
      {!r ? (
        <Card className="text-sm text-subtle">
          Select the variables and run a test on the filtered rows. Missing
          pairs are excluded.
        </Card>
      ) : (
        <Card className="space-y-4 text-sm">
          <h2 className="text-lg font-semibold">{r.label}</h2>
          <dl className="grid grid-cols-2 sm:grid-cols-3 gap-4">
            {Object.entries({
              Statistic: fmt(r.statistic),
              "p-value": r.p < 1e-6 ? "< 0.000001" : fmt(r.p),
              "Sample size": fmt(r.n),
            }).map(([key, v]) => (
              <div key={key}>
                <dt className="text-subtle">{key}</dt>
                <dd className="mt-1 text-xl font-semibold tabular-nums">{v}</dd>
              </div>
            ))}
          </dl>
          {r.effect && (
            <p className="bg-muted rounded-xl p-4">
              {r.effect.name} · <strong>{fmt(r.effect.value)}</strong>
            </p>
          )}
          <p>{r.excluded} rows excluded for missing test values.</p>
          {r.groups.length > 0 && (
            <ul>
              {r.groups.map((g, i) => (
                <li className="wrap-anywhere" key={i}>
                  {g.name} · n = {fmt(g.n)} · mean {fmt(g.mean)}
                </li>
              ))}
            </ul>
          )}
          <h3 className="font-semibold">Assumptions and limitations</h3>
          <ul className="list-disc pl-5 space-y-2 text-subtle">
            {[...r.assumptions, ...r.warnings].map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}
