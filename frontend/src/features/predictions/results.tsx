import { useMutation } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, Table } from "@/components/ui/primitives";
import { Failure } from "@/features/datasets/shared";
import { downloadFile } from "@/lib/api/client";
import { Plot } from "@/features/training/plots";
import { type Result, waterfall, escapeLabel as safe } from "./contracts";

export function DownloadButton({
  url,
  name,
  title,
}: {
  url: string;
  name: string;
  title: string;
}) {
  const action = useMutation({ mutationFn: () => downloadFile(url, name) });
  return (
    <div>
      <Button
        variant="outline"
        disabled={action.isPending}
        onClick={() => action.mutate()}
      >
        <Download size={15} />
        {action.isPending ? "Preparing…" : title}
      </Button>
      <Failure error={action.error} />
    </div>
  );
}
function fmt(v: unknown) {
  return typeof v === "number"
    ? Number(v.toPrecision(6)).toString()
    : String(v ?? "Missing");
}
function delta([a, b]: number[]) {
  return (b > a ? "+" : "") + fmt(b - a);
}
export function Results({ data, url }: { data: Result; url: string }) {
  const a = data.analysis,
    bulk = data.mode === "bulk";
  return (
    <section className="space-y-4 min-w-0" aria-live="polite">
      <Card className="space-y-4">
        <div className="flex flex-wrap justify-between gap-3 items-center">
          <h2 className="font-semibold">Prediction results · {data.count}</h2>
          <DownloadButton
            name="predictions.csv"
            url={url + "/history/" + data.id + "/download"}
            title="Download results"
          />
        </div>
        {bulk && data.count > 50 && (
          <p>First 50 records shown. Download all {data.count} as CSV.</p>
        )}
        {bulk ? (
          <Table>
            <thead>
              <tr>
                <th>Row</th>
                <th>Prediction</th>
                <th>Class probabilities</th>
              </tr>
            </thead>
            <tbody>
              {data.rows.map((r, i) => (
                <tr key={i}>
                  <td>{i + 1}</td>
                  <td>{fmt(r.prediction)}</td>
                  <td>
                    {r.probabilities
                      ? Object.entries(r.probabilities)
                          .map(([c, v]) => c + " " + fmt(v))
                          .join(" · ")
                      : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </Table>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {data.rows.map((r, i) => (
              <div
                className="rounded-xl bg-muted p-4 space-y-2 break-all"
                key={i}
              >
                <h3 className="text-subtle text-sm">
                  {i ? "Updated prediction" : "Original prediction"}
                </h3>
                <strong className="text-2xl">{fmt(r.prediction)}</strong>
                {Object.entries(r.probabilities ?? {})
                  .sort((l, r) => r[1] - l[1])
                  .map(([c, v]) => (
                    <div
                      key={c}
                      className="grid grid-cols-3 gap-2 items-center text-sm"
                    >
                      <span>{c}</span>
                      <progress
                        aria-label={c}
                        className="w-full accent-blue-500"
                        max={1}
                        value={v}
                      />
                      <span>{fmt(100 * v)}%</span>
                    </div>
                  ))}
                <details>
                  <summary>Input record</summary>
                  {Object.entries(r.inputs).map(([k, v]) => (
                    <p key={k}>
                      {k} · {fmt(v)}
                    </p>
                  ))}
                </details>
              </div>
            ))}
          </div>
        )}
      </Card>
      {a && <Analysis a={a} rows={data.rows} />}
    </section>
  );
}
function Analysis({
  a,
  rows,
}: {
  a: NonNullable<Result["analysis"]>;
  rows: Result["rows"];
}) {
  const ordered = [...a.features].sort((l, r) => r.importance - l.importance),
    top = ordered.slice(0, 10).reverse();
  const f = ordered.find((x) => x.name === a.feature)!;
  const compare = rows.length === 2;
  const kind = a.method.startsWith("SHAP") ? "SHAP" : "Ordered replacement";
  const perm = [...ordered]
    .sort((l, r) => Math.abs(r.permutation ?? 0) - Math.abs(l.permutation ?? 0))
    .slice(0, 10)
    .reverse();
  return (
    <>
      <Card className="space-y-3 break-words">
        <h2 className="font-semibold">
          {a.method} · {a.target}
        </h2>
        <p>{a.summary}</p>
        {compare && (
          <>
            <h3 className="font-medium">
              Prediction difference · {delta(a.scores)} ({a.target})
            </h3>
            <p>
              Changed features ·{" "}
              {a.changed
                .map(
                  (k) =>
                    k +
                    " (" +
                    fmt(rows[0].inputs[k]) +
                    " → " +
                    fmt(rows[1].inputs[k]) +
                    ")",
                )
                .join(", ") || "None"}
            </p>
          </>
        )}
        <p className="text-sm text-subtle">
          Global estimates use {a.sample} examples from a reference of{" "}
          {a.reference}. Charts highlight up to ten features. These associations
          do not establish causation.{" "}
          {kind !== "SHAP" &&
            "Replacement contributions depend on feature order."}
        </p>
        <details open={compare}>
          <summary>Feature contributions</summary>
          <Table>
            <thead>
              <tr>
                <th>Feature</th>
                <th>Original</th>
                {compare && (
                  <>
                    <th>Updated</th>
                    <th>Change</th>
                  </>
                )}
                <th>Mean absolute</th>
                <th>{a.permutation ?? "Permutation"}</th>
              </tr>
            </thead>
            <tbody>
              {ordered.map((c) => (
                <tr key={c.name}>
                  <td>{c.name}</td>
                  <td>{fmt(c.local[0])}</td>
                  {compare && (
                    <>
                      <td>{fmt(c.local[1])}</td>
                      <td>{delta(c.local)}</td>
                    </>
                  )}
                  <td>{fmt(c.importance)}</td>
                  <td>{c.permutation === null ? "—" : fmt(c.permutation)}</td>
                </tr>
              ))}
            </tbody>
          </Table>
        </details>
      </Card>
      <div className="grid gap-4 xl:grid-cols-2">
        <Plot
          title={kind + " waterfall · original"}
          x="Score"
          y=""
          traces={[waterfall(a)]}
        />
        <Plot
          title={kind + " global importance"}
          x="Mean absolute contribution"
          y=""
          traces={[
            {
              type: "bar",
              orientation: "h",
              x: top.map((c) => c.importance),
              y: top.map((c) => safe(c.name)),
            },
          ]}
        />
        <Plot
          title={kind + " summary"}
          x="Contribution"
          y=""
          traces={top.map((c) => ({
            type: "scatter",
            mode: "markers",
            showlegend: false,
            name: safe(c.name),
            x: c.summary,
            y: c.summary.map(() => safe(c.name)),
            text: c.observations.map(safe),
            marker: { opacity: 0.6, size: 9 },
          }))}
        />
        <Plot
          title={kind + " dependence"}
          x={String(safe(f.name))}
          y="Contribution"
          traces={[
            {
              type: "scatter",
              mode: "markers",
              x: f.observations.map(safe),
              y: f.summary,
            },
          ]}
        />
        <Plot
          title="Partial dependence"
          x={String(safe(f.name))}
          y="Mean score"
          traces={[
            {
              type: "scatter",
              mode: a.partial.every(([v]) => typeof v === "number")
                ? "lines+markers"
                : "markers",
              x: a.partial.map(([v]) => safe(v)),
              y: a.partial.map(([, v]) => v),
            },
          ]}
        />
        {a.permutation ? (
          <Plot
            title="Permutation importance · development sample"
            x={a.permutation}
            y=""
            traces={[
              {
                type: "bar",
                orientation: "h",
                x: perm.map((c) => c.permutation),
                y: perm.map((c) => safe(c.name)),
              },
            ]}
          />
        ) : (
          <Card>
            Permutation scoring is unavailable for this task, feature count or
            sample.
          </Card>
        )}
      </div>
    </>
  );
}
