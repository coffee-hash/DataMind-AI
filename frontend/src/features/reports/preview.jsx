import { useRef, useState, useEffect } from "react";
import { Card, Table } from "@/components/ui/primitives";
import { Plot } from "@/features/training/plots";
import { escapeLabel } from "@/features/predictions/contracts";
import { z } from "zod";

const block = z.object({
  label: z.string(),
  text: z.string(),
  chart: z.enum(["line", "bar"]).nullable(),
  columns: z.array(z.string()),
  rows: z.array(
    z.array(z.union([z.string(), z.number(), z.boolean(), z.null()])),
  ),
});
export const snapshot = z.object({
  id: z.uuid(),
  saved: z.boolean(),
  document: z.object({
    title: z.string(),
    generated: z.string(),
    project: z.string(),
    template: z.string(),
    sources: z.array(z.object({ label: z.string() })),
    skipped: z.array(z.string()),
    sections: z.array(
      z.object({ key: z.string(), title: z.string(), blocks: z.array(block) }),
    ),
  }),
});

// Keep the table available immediately. Allocate Plotly only near the viewport.
function ReportPlot({ title, x, y, traces }) {
  const anchor = useRef(null);
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          setVisible(true);
          observer.disconnect();
        }
      },
      { rootMargin: "400px" },
    );
    observer.observe(anchor.current);
    return () => observer.disconnect();
  }, []);
  return (
    <div className="min-h-80" ref={anchor} data-report-chart="">
      {visible && <Plot title={title} x={x} y={y} traces={traces} />}
    </div>
  );
}

function Evidence({ item }) {
  const { label, text, columns, rows, chart } = item;
  return (
    <div className="space-y-3">
      <h3 className="font-semibold text-accent">{label}</h3>
      {text && <p className="whitespace-pre-wrap text-sm leading-6">{text}</p>}
      {chart && (
        <ReportPlot
          title={label}
          x={escapeLabel(columns[0])}
          y={escapeLabel(columns[1])}
          traces={[
            {
              type: chart === "bar" ? "bar" : "scatter",
              mode: "lines+markers",
              x: rows.map((r) => escapeLabel(r[0])),
              y: rows.map((r) => r[1]),
            },
          ]}
        />
      )}
      {columns.length > 0 && (
        <div className="max-h-96 overflow-auto rounded-xl border">
          <Table>
            <thead className="bg-muted">
              <tr>
                {columns.map((c, i) => (
                  <th key={i}>{c}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, i) => (
                <tr key={i}>
                  {row.map((v, j) => (
                    <td key={j} className="min-w-28">
                      {String(v ?? "—")}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </Table>
        </div>
      )}
    </div>
  );
}
export function Preview({ doc }) {
  return (
    <article className="space-y-5 wrap-anywhere">
      <div className="rounded-2xl bg-slate-900 text-white p-7 border-b-4 border-teal-400">
        <p className="uppercase text-xs tracking-widest text-teal-300">
          {doc.template}
        </p>
        <h2 className="text-3xl font-bold my-4">{doc.title}</h2>
        <p className="text-sm">
          {doc.project} · {new Date(doc.generated).toLocaleString()}
        </p>
        <p className="mt-3 text-sm text-slate-300">
          {doc.sources.map((s) => s.label).join(" • ")}
        </p>
      </div>
      {doc.skipped.length > 0 && (
        <details className="text-subtle text-sm">
          <summary className="cursor-pointer">
            {doc.skipped.length} sections omitted because results were
            unavailable
          </summary>
          {doc.skipped.join(", ")}
        </details>
      )}
      {doc.sections
        .filter((s) => s.key !== "cover")
        .map((s) => (
          <Card key={s.key} id={s.key} className="space-y-5 scroll-mt-24">
            <h2 className="text-xl font-bold">{s.title}</h2>
            {s.key === "contents" ? (
              <ol className="columns-1 md:columns-2">
                {doc.sections
                  .filter((x) => !["contents", "cover"].includes(x.key))
                  .map((x) => (
                    <li key={x.key}>
                      <a
                        href={"#" + x.key}
                        className="text-accent hover:underline"
                      >
                        {x.title}
                      </a>
                    </li>
                  ))}
              </ol>
            ) : (
              s.blocks.map((b, i) => <Evidence item={b} key={i} />)
            )}
          </Card>
        ))}
    </article>
  );
}
