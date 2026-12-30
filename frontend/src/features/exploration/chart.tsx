import { useRef, useEffect, useState, type ReactNode } from "react";
import { useTheme } from "next-themes";
import { Download } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, Table } from "@/components/ui/primitives";
import { notify } from "@/components/feedback";
import { figure } from "./figure";
import { type Plot, title, kinds, fmt } from "./schema";

function DataTable({ plot }: { plot: Plot }) {
  const s = plot.series[0];
  const pair = plot.config.kind === "pair";
  const header = s.z
    ? ["Row", ...s.x]
    : pair
      ? plot.series.map((col) => col.name)
      : ["Series", "Value", "Measure", "Size"];
  const rows = s.z
    ? s.z.map((row, i) => [s.y![i], ...row])
    : pair
      ? s.x.map((_, i) => plot.series.map((col) => col.x[i]))
      : plot.series.flatMap((col) =>
          col.x.map((x, i) => [
            col.name,
            col.ranges?.[i] ?? x,
            col.y?.[i],
            col.sizes?.[i],
          ]),
        );
  return (
    <details className="mt-3 text-xs text-subtle group">
      <summary className="cursor-pointer font-medium">
        Chart data ·{" "}
        {rows.length > 100 ? "first 100 rows" : rows.length + " rows"}
      </summary>
      <div className="max-h-64 overflow-auto mt-3">
        <Table>
          <thead>
            <tr>
              {header.map((h, i) => (
                <th key={i}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.slice(0, 100).map((row, i) => (
              <tr key={i}>
                {row.map((v, j) => (
                  <td key={j} className="max-w-48 truncate">
                    {typeof v === "number" ? fmt(v) : (v ?? "—")}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </Table>
      </div>
    </details>
  );
}

function Canvas({ plot }: { plot: Plot }) {
  const el = useRef<HTMLDivElement>(null);
  const { resolvedTheme } = useTheme();
  const [state, set] = useState<"pending" | "failed" | "ready">("pending");
  const c = plot.config;
  useEffect(() => {
    const target = el.current!;
    const node = document.createElement("div");
    node.style.height = "100%";
    target.appendChild(node);
    let disposed = false;
    let cleanup: (() => void) | undefined;
    async function draw() {
      const lib = await import("plotly.js-dist-min");
      if (disposed) return;
      const colors = getComputedStyle(target);
      const color = (key: string) => colors.getPropertyValue("--" + key).trim();
      const { traces, layout } = figure(
        plot,
        color("subtle"),
        color("border"),
        color("card"),
      );
      await lib.newPlot(node, traces, layout, {
        displaylogo: false,
        displayModeBar: "hover",
        modeBarButtonsToRemove: ["toImage", "lasso2d", "select2d"],
        scrollZoom: false,
      });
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
      set("ready");
    }
    void draw().catch(() => {
      if (!disposed) set("failed");
    });
    return () => {
      disposed = true;
      cleanup?.();
      node.remove();
    };
  }, [plot, resolvedTheme]);
  async function download() {
    try {
      const lib = await import("plotly.js-dist-min");
      await lib.downloadImage(el.current!.firstElementChild as HTMLElement, {
        format: "png",
        width: c.width,
        height: c.height,
        filename: "datamind-" + c.kind,
      });
    } catch {
      notify.error("Unable to download this chart.");
    }
  }
  return (
    <>
      <div
        ref={el}
        className="w-full mx-auto overflow-hidden"
        style={{ height: c.height, maxWidth: c.width }}
        role="img"
        aria-label={title(c)}
      />
      {state === "failed" && (
        <p role="alert">Chart rendering failed. Use the data table below.</p>
      )}
      <div className="flex justify-between gap-2 items-center text-xs text-subtle">
        <span>{fmt(plot.rows)} matching rows</span>
        <Button
          variant="ghost"
          disabled={state !== "ready"}
          onClick={() => void download()}
        >
          <Download />
          PNG
        </Button>
      </div>
      <DataTable plot={plot} />
    </>
  );
}

export function ChartCard({
  plot,
  children,
}: {
  plot: Plot;
  children?: ReactNode;
}) {
  const c = plot.config;
  return (
    <Card className="min-w-0 p-5">
      <div className="flex flex-wrap items-start justify-between gap-2 mb-2">
        <div className="flex-1 min-w-36">
          <div className="text-xs font-semibold text-accent">
            {kinds[c.kind]}
            {c.kind === "heatmap" ? " · " + c.method : ""}
            {c.color ? " · by " + c.color : ""}
          </div>
          <h3 className="font-semibold mt-1 wrap-anywhere">{title(c)}</h3>
        </div>
        <div className="flex flex-wrap gap-1">{children}</div>
      </div>
      {c.filters.length > 0 && (
        <p className="text-xs text-subtle wrap-anywhere">
          {c.filters
            .map((f) => [f.column, f.op, f.value].join(" "))
            .join(" · ")}
        </p>
      )}
      {plot.notes.map((note) => (
        <p
          className="text-xs mt-2 text-subtle leading-5 wrap-anywhere"
          key={note}
        >
          {note}
        </p>
      ))}
      {plot.series.length > 0 && <Canvas plot={plot} />}
    </Card>
  );
}
