import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { Card, Table } from "@/components/ui/primitives";
import { Button } from "@/components/ui/button";
import { Failure } from "@/features/datasets/shared";
import { Plot } from "@/features/training/plots";
import { downloadFile } from "@/lib/api/client";
import { type Result, plotData } from "./contracts";

export function Results({ data, url }: { data: Result; url: string }) {
  const [page, setPage] = useState(0);
  const dl = useMutation({
    mutationFn: () =>
      downloadFile(url + "/history/" + data.id + "/download", "query.csv"),
  });
  const start = page * 25,
    chart = plotData(data);
  return (
    <section className="space-y-4 min-w-0">
      <Card className="space-y-4">
        <div className="flex flex-wrap justify-between items-center gap-3">
          <h2 className="font-semibold text-lg">Query results</h2>
          <Button
            variant="outline"
            disabled={dl.isPending}
            onClick={() => dl.mutate()}
          >
            <Download />
            Export CSV
          </Button>
        </div>
        <Failure error={dl.error} />
        <div className="rounded-xl bg-muted p-4 space-y-1 text-sm wrap-anywhere">
          <p className="text-subtle">
            {data.source} · {new Date(data.created).toLocaleString()}
            {data.attempts > 1 ? " · Corrected once" : ""}
          </p>
          {data.question && <p className="font-semibold">{data.question}</p>}
          <p>{data.summary}</p>
          {data.limited && (
            <p>
              Table, chart and export are limited to the first 1,000 rows.
              Filter or aggregate for a smaller result.
            </p>
          )}
        </div>
        <details>
          <summary className="text-accent cursor-pointer text-sm">
            {data.question ? "Generated SQL" : "Executed SQL"}
          </summary>
          <pre className="mt-2 whitespace-pre-wrap break-all text-sm">
            {data.sql}
          </pre>
        </details>
        {data.rows.length > 0 && (
          <Table>
            <thead>
              <tr>
                {data.columns.map((c, i) => (
                  <th className="whitespace-nowrap" key={i}>
                    {c}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.rows.slice(start, start + 25).map((r, i) => (
                <tr key={i}>
                  {r.map((v, j) => (
                    <td key={j} className="max-w-80 break-words tabular-nums">
                      {v === null ? (
                        <span className="text-subtle italic">NULL</span>
                      ) : (
                        String(v)
                      )}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </Table>
        )}
        {data.rows.length > 25 && (
          <div className="flex flex-wrap gap-2 items-center text-sm">
            <Button
              variant="outline"
              disabled={!page}
              onClick={() => setPage(page - 1)}
            >
              Previous
            </Button>
            {start + 1}–{Math.min(start + 25, data.rows.length)} of{" "}
            {data.rows.length}
            <Button
              variant="outline"
              disabled={start + 25 >= data.rows.length}
              onClick={() => setPage(page + 1)}
            >
              Next
            </Button>
          </div>
        )}
      </Card>
      {chart ? (
        <div className="space-y-2">
          <h2 className="font-semibold">
            Suggested visualization ·{" "}
            {data.chart?.kind === "metrics" ? "bar" : data.chart?.kind}
          </h2>
          {chart.limited && (
            <p className="text-sm text-subtle">Showing the first 40 bars.</p>
          )}
          <Plot {...chart} />
        </div>
      ) : (
        <p className="text-sm text-subtle">
          A table is the clearest view for this result. Select a dimension and a
          numeric measure for a chart.
        </p>
      )}
    </section>
  );
}
