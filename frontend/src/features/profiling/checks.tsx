import { useState } from "react";
import { SlidersHorizontal, ArrowRight } from "lucide-react";
import { Card } from "@/components/ui/primitives";
import { Button } from "@/components/ui/button";
import { control } from "@/features/datasets/shared";
import { fmt, type Report, type Settings } from "./report";

type Props = {
  data: Report;
  update: (change: Settings) => void;
  pending: boolean;
};
export function Breakdown({ data, update, pending }: Props) {
  const [weights, setWeights] = useState<Record<string, number | string>>(
    data.weights,
  );
  return (
    <Card id="score">
      <h2 className="flex gap-2 items-center font-semibold">
        <SlidersHorizontal size={18} className="text-accent" />
        Score breakdown
      </h2>
      <p className="text-sm text-subtle my-3">
        Start at 100. Each deduction equals 100 × affected fraction × weight ÷
        applicable weight ({data.active_weight}). Checks marked N/A are
        excluded. Zero weight keeps a finding advisory. Totals are rounded to
        hundredths.
      </p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          update({
            weights: Object.fromEntries(
              Object.entries(weights).map(([key, v]) => [key, Number(v)]),
            ),
          });
        }}
      >
        <div className="divide-y">
          {data.checks.map((c) => (
            <div
              key={c.key}
              className="flex flex-wrap items-center py-4 gap-x-5 gap-y-2"
            >
              <div className="flex-auto w-64">
                <h3 className="text-sm font-medium">
                  {c.title}
                  {c.sampled && " · Sampled"}
                </h3>
                <p className="text-xs text-subtle mt-1">{c.rule}</p>
                <p className="text-xs mt-1">
                  {c.reason
                    ? "N/A · " + c.reason
                    : fmt(c.hits) + " / " + fmt(c.total) + " " + c.unit}
                </p>
              </div>
              <label className="text-xs text-subtle">
                Weight{" "}
                <input
                  type="number"
                  aria-label={c.title + " weight"}
                  required
                  min="0"
                  max="100"
                  className={control + " ml-2 w-20"}
                  value={weights[c.key] ?? ""}
                  onChange={(e) =>
                    setWeights({
                      ...weights,
                      [c.key]:
                        e.target.value === "" ? "" : e.target.valueAsNumber,
                    })
                  }
                />
              </label>
              <span className="text-right w-20 font-semibold tabular-nums text-sm">
                {c.reason
                  ? "N/A"
                  : c.deduction
                    ? "−" + c.deduction.toFixed(2)
                    : !c.weight
                      ? "Advisory"
                      : "0.00"}
              </span>
            </div>
          ))}
        </div>
        <div className="flex flex-wrap mt-3 gap-3">
          <Button disabled={pending}>Save weights</Button>
          <Button
            type="button"
            variant="outline"
            disabled={pending}
            onClick={() => setWeights(data.defaults)}
          >
            Use defaults
          </Button>
        </div>
      </form>
    </Card>
  );
}

function Pairs({ data }: { data: Report }) {
  const [count, setCount] = useState(10);
  return (
    <div className="mt-3 max-h-64 overflow-auto">
      {data.correlations.slice(0, count).map(({ a, b, r }) => (
        <p key={a + "-" + b}>
          {data.columns[a].name} ↔ {data.columns[b].name} · r = {fmt(r)}
        </p>
      ))}
      {count < data.correlations.length && (
        <Button variant="ghost" onClick={() => setCount(count + 50)}>
          Show more pairs
        </Button>
      )}
    </div>
  );
}

export function Recommendations({
  data,
  inspect,
}: {
  data: Report;
  inspect: (i: number) => void;
}) {
  const issues = data.checks
    .filter((c) => c.hits)
    .sort(
      (a, b) =>
        b.deduction - a.deduction || b.hits / b.total - a.hits / a.total,
    );
  return (
    <Card className="min-w-0">
      <div className="flex justify-between gap-3 flex-wrap items-center">
        <h2 className="font-semibold">Cleaning recommendations</h2>
        <a
          href="#score"
          className="text-accent text-sm inline-flex gap-2 items-center"
        >
          Score breakdown <ArrowRight size={14} />
        </a>
      </div>
      <p className="text-sm text-subtle mt-2 mb-3">
        Ordered by points deducted. Review each finding before changing the
        data.
      </p>
      {!issues.length && (
        <p className="text-sm rounded-xl bg-muted p-5">
          No findings under the applicable checks.
        </p>
      )}
      <div className="divide-y">
        {issues.map((c, i) => (
          <div className="flex gap-3 py-4 text-sm" key={c.key}>
            <span className="bg-muted shrink-0 w-7 h-7 rounded-full flex items-center justify-center font-semibold text-xs">
              {i + 1}
            </span>
            <div className="min-w-0 flex-1">
              <div className="flex gap-2 justify-between">
                <h3 className="font-semibold">
                  {c.title}
                  {c.sampled && " · Sampled"}
                </h3>
                <span className="text-xs font-semibold text-accent shrink-0">
                  {!c.weight
                    ? "Advisory"
                    : c.deduction
                      ? "−" + c.deduction.toFixed(2) + " pts"
                      : "<0.01 pts"}
                </span>
              </div>
              <p className="text-subtle my-1">
                {fmt(c.hits)} of {fmt(c.total)} {c.unit} · {c.action}
              </p>
              {c.affected.length > 0 && (
                <details className="text-xs mt-2 wrap-anywhere">
                  <summary className="cursor-pointer font-medium text-accent">
                    Inspect {c.affected.length}{" "}
                    {c.affected.length === 1 ? "column" : "columns"}
                  </summary>
                  {c.key === "correlations" && <Pairs data={data} />}
                  <div className="mt-2 space-y-1 max-h-60 overflow-auto">
                    {c.affected.map((index) => {
                      const col = data.columns[index];
                      return (
                        <div key={index}>
                          <button
                            className="text-accent font-semibold cursor-pointer text-left"
                            onClick={() => inspect(index)}
                          >
                            {col.name}
                          </button>
                          {c.key === "variants" &&
                            " · " +
                              col.variants +
                              " groups · " +
                              col.examples
                                .map((group) =>
                                  group
                                    .map((v) => JSON.stringify(v))
                                    .join(" / "),
                                )
                                .join(", ")}
                          {c.key === "invalid" &&
                            " · " +
                              col.invalid +
                              " of " +
                              col.checked +
                              " outside " +
                              col.inferred +
                              " pattern"}
                        </div>
                      );
                    })}
                  </div>
                </details>
              )}
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}
