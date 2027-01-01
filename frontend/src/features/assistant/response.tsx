import { useState } from "react";
import Link from "next/link";
import Markdown from "react-markdown";
import { ArrowUpDown, Download } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Table } from "@/components/ui/primitives";
import { control } from "@/features/datasets/shared";
import { Plot } from "@/features/training/plots";
import { plotData } from "@/features/analytics/contracts";
import { arrange, type Grid, type Reply } from "./contracts";

function Interactive({ data }: { data: Grid }) {
  const [term, filter] = useState(""),
    [page, go] = useState(0),
    [index, sort] = useState(-1),
    [desc, reverse] = useState(false);
  const rows = arrange(data.rows, term, index, desc),
    chart = plotData(data);
  return (
    <div className="space-y-3 min-w-0">
      {chart && (
        <>
          <Plot {...chart} />
          {chart.limited && <p>Chart shows the first 40 bars.</p>}
        </>
      )}
      <input
        className={control}
        placeholder="Filter table…"
        aria-label="Filter table"
        value={term}
        onChange={(e) => {
          filter(e.target.value);
          go(0);
        }}
      />
      <Table>
        <thead>
          <tr>
            {data.columns.map((c, i) => (
              <th
                key={i}
                aria-sort={
                  index !== i ? "none" : desc ? "descending" : "ascending"
                }
              >
                <button
                  className="flex items-center gap-2 whitespace-nowrap"
                  onClick={() => {
                    reverse(index === i && !desc);
                    sort(i);
                    go(0);
                  }}
                >
                  {c}
                  <ArrowUpDown size={14} />
                </button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.slice(page * 10, page * 10 + 10).map((r, i) => (
            <tr key={i}>
              {r.map((v, j) => (
                <td key={j} className="max-w-80 wrap-anywhere">
                  {String(v ?? "NULL")}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </Table>
      <div className="flex gap-2 flex-wrap items-center text-xs text-subtle">
        {rows.length} matching rows
        {rows.length > 10 && (
          <>
            <Button
              variant="outline"
              onClick={() => go(page - 1)}
              disabled={!page}
            >
              Previous
            </Button>
            {page + 1} / {Math.ceil(rows.length / 10)}
            <Button
              variant="outline"
              disabled={(page + 1) * 10 >= rows.length}
              onClick={() => go(page + 1)}
            >
              Next
            </Button>
          </>
        )}
      </div>
    </div>
  );
}

function exportReport(m: Reply) {
  const text =
    m.content +
    "\n\n## Sources\n" +
    m.sources?.map((s) => "- " + s.title).join("\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], { type: "text/markdown" }));
  link.download = "project-brief.md";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

export function ResponseCard({
  m,
  confirm,
  latest,
  busy,
  training,
}: {
  m: Reply;
  confirm: () => void;
  latest: boolean;
  busy: boolean;
  training: string;
}) {
  const plan = m.plan;
  if (m.role === "user")
    return (
      <div className="bg-blue-500/10 ml-auto rounded-2xl rounded-br-sm max-w-[92%] w-fit px-4 py-3 whitespace-pre-wrap wrap-anywhere">
        {m.content}
      </div>
    );
  return (
    <article className="space-y-4 min-w-0 wrap-anywhere border-b pb-5">
      <p className="text-xs text-accent font-semibold">
        DataMind · {m.provider} · {m.tool?.replaceAll("_", " ")}
      </p>
      <div className="leading-7 [&_p+p]:mt-3 [&_ul]:list-disc [&_ul]:pl-5 [&_li]:mb-2">
        <Markdown
          skipHtml
          allowedElements={[
            "p",
            "strong",
            "em",
            "ul",
            "ol",
            "li",
            "code",
            "br",
          ]}
          unwrapDisallowed
        >
          {m.content}
        </Markdown>
      </div>
      {m.sql && (
        <details>
          <summary className="cursor-pointer text-accent">
            Validated SQL
          </summary>
          <pre className="bg-muted p-3 rounded-lg whitespace-pre-wrap text-xs">
            {m.sql}
          </pre>
        </details>
      )}
      {m.table && m.table.rows.length > 0 && <Interactive data={m.table} />}
      {m.tool === "generate_report" && (
        <Button variant="outline" onClick={() => exportReport(m)}>
          <Download />
          Download brief
        </Button>
      )}
      {plan && (
        <div className="rounded-xl bg-muted p-4 space-y-2">
          <h3 className="font-semibold">Training proposal · {plan.task}</h3>
          <p>Target · {plan.target}</p>
          <p>Features · {plan.features.join(", ")}</p>
          <p>
            {plan.algorithms.join(", ")} + baseline · {plan.folds} folds ·{" "}
            {plan.test_percent}% test · {plan.metric} · seed {plan.seed} ·{" "}
            {plan.seconds}s limit
          </p>
          {m.status === "pending" &&
            (latest ? (
              <Button disabled={busy} onClick={confirm}>
                Confirm and start training
              </Button>
            ) : (
              <p>Superseded proposal</p>
            ))}
          <Link className="block text-accent font-medium" href={training}>
            {m.job
              ? "Track training in AutoML"
              : "Review alternatives in AutoML"}
          </Link>
        </div>
      )}
      {!!m.sources?.length && (
        <details className="text-xs">
          <summary className="cursor-pointer text-accent font-medium">
            Sources · {m.sources.length}
          </summary>
          {m.sources.map((s, i) => (
            <div className="mt-3 p-3 bg-muted rounded-lg" key={s.key}>
              <strong>
                [{i + 1}] {s.title}
              </strong>
              <p className="mt-1 leading-5 whitespace-pre-wrap">{s.excerpt}</p>
            </div>
          ))}
        </details>
      )}
    </article>
  );
}
