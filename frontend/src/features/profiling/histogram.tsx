import { useEffect, useRef, useState } from "react";
import { useTheme } from "next-themes";
import { fmt, type Column } from "./report";

type Bins = NonNullable<Column["numbers"]>["histogram"];

export function Histogram({ bins }: { bins: Bins }) {
  const root = useRef<HTMLDivElement>(null);
  const { resolvedTheme } = useTheme();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const el = root.current!;
    let cancelled = false;
    let clean: (() => void) | undefined;
    async function plot() {
      const plotly = await import("plotly.js-basic-dist-min");
      if (cancelled) return;
      const color = (key: string) =>
        getComputedStyle(el)
          .getPropertyValue("--" + key)
          .trim();
      await plotly.newPlot(
        el,
        [
          {
            type: "bar",
            x: bins.map((_, i) => i),
            y: bins.map((b) => b.count),
            marker: { color: color("accent"), cornerradius: 4 },
            textposition: "none",
            text: bins.map((b) => fmt(b.from) + " – " + fmt(b.to)),
            hovertemplate: "%{text}<br>%{y} values<extra></extra>",
          },
        ],
        {
          paper_bgcolor: "transparent",
          plot_bgcolor: "transparent",
          font: { color: color("subtle") },
          margin: { l: 42, b: 28, t: 12, r: 28 },
          bargap: 0.1,
          xaxis: {
            tickvals: bins.length > 1 ? [0, bins.length - 1] : [0],
            ticktext: [fmt(bins[0].from), fmt(bins.at(-1)!.to)],
            fixedrange: true,
            automargin: true,
          },
          yaxis: {
            rangemode: "tozero",
            gridcolor: color("border"),
            fixedrange: true,
            automargin: true,
          },
        },
        { displayModeBar: false },
      );
      if (cancelled) {
        plotly.purge(el);
        return;
      }
      const observer = new ResizeObserver(() => {
        if (el.clientWidth) void plotly.Plots.resize(el).catch(() => {});
      });
      observer.observe(el);
      clean = () => {
        observer.disconnect();
        plotly.purge(el);
      };
    }
    void plot().catch(() => {
      if (!cancelled) setFailed(true);
    });
    return () => {
      cancelled = true;
      clean?.();
    };
  }, [bins, resolvedTheme]);
  return (
    <>
      <div
        role="img"
        aria-label="Value distribution histogram"
        ref={root}
        className={failed ? "hidden" : "h-44 w-full overflow-hidden"}
      />
      <details open={failed} className="text-xs text-subtle mt-2">
        <summary className="cursor-pointer">Bin counts</summary>
        {bins.map((b, i) => (
          <div className="flex justify-between py-1" key={i}>
            <span>
              {fmt(b.from)} – {fmt(b.to)}
            </span>
            {fmt(b.count)}
          </div>
        ))}
      </details>
    </>
  );
}
