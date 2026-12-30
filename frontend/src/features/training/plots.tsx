import { useEffect, useRef, useState } from "react";
import { useTheme } from "next-themes";
import { Card, Table } from "@/components/ui/primitives";
import { fmt, type Row } from "./metrics";

export function Plot({
  title,
  traces,
  x,
  y,
}: {
  title: string;
  traces: object[];
  x: string;
  y: string;
}) {
  const root = useRef<HTMLDivElement>(null);
  const { resolvedTheme } = useTheme();
  const [failed, fail] = useState(false);
  const data = JSON.stringify(traces);
  useEffect(() => {
    const target = root.current!;
    const node = document.createElement("div");
    target.appendChild(node);
    let disposed = false,
      cleanup: (() => void) | undefined;
    async function render() {
      const lib = await import("plotly.js-dist-min");
      if (disposed) return;
      const colors = getComputedStyle(target);
      const axis = {
        automargin: true,
        gridcolor: colors.getPropertyValue("--border"),
        zeroline: false,
      };
      await lib.newPlot(
        node,
        JSON.parse(data),
        {
          height: 285,
          margin: { l: 50, r: 15, t: 14, b: 50 },
          font: { color: colors.color },
          paper_bgcolor: "transparent",
          plot_bgcolor: "transparent",
          xaxis: { ...axis, title: { text: x } },
          yaxis: { ...axis, title: { text: y } },
          legend: { orientation: "h", y: -0.28 },
          colorway: ["#3984ef", "#15aa90", "#e48635", "#b28afb", "#df668c"],
        },
        { displaylogo: false, responsive: true },
      );
      if (disposed) {
        lib.purge(node);
        return;
      }
      const observer = new ResizeObserver(() => {
        if (node.clientWidth) void lib.Plots.resize(node).catch(() => {});
      });
      observer.observe(target);
      cleanup = () => {
        observer.disconnect();
        lib.purge(node);
      };
    }
    void render().catch(() => {
      if (!disposed) fail(true);
    });
    return () => {
      disposed = true;
      cleanup?.();
      node.remove();
    };
  }, [data, x, y, resolvedTheme]);
  return (
    <Card className="min-w-0">
      <h3 className="font-semibold">{title}</h3>
      <div ref={root} className="min-h-72 overflow-hidden" />
      {failed && <p role="alert">Chart unavailable.</p>}
    </Card>
  );
}
function series(points: number[][], name: string, mode = "lines") {
  return {
    name,
    mode,
    type: "scatter",
    x: points.map((v) => v[0]),
    y: points.map((v) => v[1]),
  };
}
const safe = (text: string) =>
  text.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
export function Diagnostics({ row, metric }: { row: Row; metric: string }) {
  const r = row.report;
  if (!r) return null;
  const p = r.plot;
  return (
    <section className="space-y-4 min-w-0">
      <h2 className="font-semibold text-lg">{row.algorithm}</h2>
      <p className="text-sm text-subtle">
        Diagnostics use the last validation fold ({r.rows.toLocaleString()}{" "}
        rows). Plots show up to 500 observations or 300 curve points. The
        leaderboard averages all folds.
      </p>
      <div className="grid gap-4 xl:grid-cols-2">
        {p.matrix && (
          <Card className="min-w-0">
            <h3 className="font-semibold">Confusion matrix</h3>
            <p className="text-xs text-subtle my-2">
              Actual rows · predicted columns
            </p>
            <div className="overflow-auto max-h-80">
              <Table>
                <thead>
                  <tr>
                    <th>Class</th>
                    {p.labels?.map((v, i) => (
                      <th key={i}>{v}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {p.matrix.map((line, i) => (
                    <tr key={i}>
                      <th>{p.labels?.[i]}</th>
                      {line.map((n, j) => (
                        <td
                          key={j}
                          className={
                            i === j ? "bg-blue-500/10 font-semibold" : ""
                          }
                        >
                          {n}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </Table>
            </div>
          </Card>
        )}
        {p.curves && (
          <>
            <Plot
              title="ROC · one vs rest"
              x="False positive rate"
              y="True positive rate"
              traces={p.curves.map((c) => series(c.roc, safe(c.label)))}
            />
            <Plot
              title="Precision–recall"
              x="Recall"
              y="Precision"
              traces={p.curves.map((c) => series(c.pr, safe(c.label)))}
            />
          </>
        )}
        {p.actual &&
          (p.times ? (
            <Plot
              title="Forecast vs actual"
              x="Time"
              y="Target"
              traces={["Actual", "Forecast"].map((name, i) => ({
                name,
                x: p.times?.map(safe),
                y: p.actual?.map((pt) => pt[i]),
                mode: "lines+markers",
                type: "scatter",
              }))}
            />
          ) : (
            <Plot
              title="Actual vs predicted"
              x="Actual"
              y="Predicted"
              traces={[series(p.actual, "Rows", "markers")]}
            />
          ))}
        {p.residuals && (
          <Plot
            title={"Residuals · mean " + fmt(p.bias) + " · SD " + fmt(p.spread)}
            x="Prediction"
            y="Actual − prediction"
            traces={[series(p.residuals, "Rows", "markers")]}
          />
        )}
        {p.sizes && (
          <Plot
            title={"Cluster sizes · " + p.noise + " noise rows"}
            x="Cluster"
            y="Rows"
            traces={[
              { type: "bar", x: p.sizes.map((_, i) => i + 1), y: p.sizes },
            ]}
          />
        )}
        {r.learning.length > 0 && (
          <Plot
            title="Learning curve"
            x="Training rows"
            y={metric}
            traces={["Training", "Validation"]
              .map((name, i) => ({
                name,
                x: r.learning.map((v) => v[0]),
                y: r.learning.map((v) => v[i + 1]),
                mode: "lines+markers",
                type: "scatter",
              }))
              .filter((t) => t.y.some((v) => v !== null))}
          />
        )}
        <Plot
          title="Validation by fold"
          x="Fold"
          y={metric}
          traces={[
            { type: "bar", x: r.folds.map((_, i) => i + 1), y: r.folds },
          ]}
        />
      </div>
    </section>
  );
}
