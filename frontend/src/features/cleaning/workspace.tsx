"use client";
import { useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useQuery, useMutation } from "@tanstack/react-query";
import {
  ArrowRight,
  History,
  Redo2,
  Undo2,
  Save,
  Sparkles,
  ScanEye,
  GitBranch,
  Download,
  CheckCircle2,
} from "lucide-react";
import { api, downloadFile } from "@/lib/api/client";
import { Button } from "@/components/ui/button";
import { Card, Table, Skeleton } from "@/components/ui/primitives";
import { ErrorState, notify } from "@/components/feedback";
import {
  useScope,
  detail,
  type Detail,
  Heading,
  control,
  Failure,
  saved,
} from "@/features/datasets/shared";
import {
  initial,
  edit,
  type Timeline,
  type Config,
  type Comparison,
  comparison,
  suggestions,
  history,
  stored,
  allowed,
  titles,
} from "./recipe";
import { Setup, Editor } from "./editor";

function Compare({ data }: { data: Comparison }) {
  return (
    <Card className="min-w-0 space-y-4">
      <h2 className="text-base font-semibold">Before and after</h2>
      <dl className="grid grid-cols-3 gap-2">
        {Object.entries({
          Rows: data.after.rows - data.before.rows,
          Columns: data.after.columns.length - data.before.columns.length,
          Missing: data.after.missing - data.before.missing,
        }).map(([label, delta]) => (
          <div key={label} className="p-3 rounded-xl bg-muted">
            <dt className="text-xs text-subtle">{label}</dt>
            <dd className="mt-1 text-lg font-semibold tabular-nums wrap-anywhere">
              {delta > 0 ? "+" : ""}
              {delta.toLocaleString()}
            </dd>
          </div>
        ))}
      </dl>
      {data.sizes.length > 1 && (
        <p className="text-xs text-subtle">
          Training {data.sizes[0]} · Validation {data.sizes[1]} · Test{" "}
          {data.sizes[2]}
          <br />
          Showing training rows only. Counts above precede balancing.
        </p>
      )}
      {(["before", "after"] as const).map((side) => {
        const frame = data[side];
        return (
          <div key={side}>
            <h3 className="font-semibold capitalize mb-1">{side}</h3>
            <p className="text-subtle mb-2 text-xs">
              {frame.rows.toLocaleString()} rows · {frame.columns.length}{" "}
              columns · {frame.missing.toLocaleString()} missing
            </p>
            <div className="rounded-lg border overflow-auto max-h-64 [&_td]:py-2 [&_th]:py-2">
              <Table aria-label={side + " preview"}>
                <thead className="bg-muted">
                  <tr>
                    {frame.columns.map((c) => (
                      <th
                        key={c}
                        className="whitespace-nowrap max-w-56 truncate"
                        title={c}
                      >
                        {c}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {frame.values.map((row, i) => (
                    <tr key={i}>
                      {row.map((v, j) => (
                        <td
                          className="max-w-56 truncate"
                          key={j}
                          title={v ?? undefined}
                        >
                          {v ?? (
                            <span className="text-subtle italic">Null</span>
                          )}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </Table>
            </div>
          </div>
        );
      })}
      {data.labels.length > 0 && (
        <p className="wrap-anywhere">
          Target labels · {data.labels.map((v, i) => i + " = " + v).join(", ")}
        </p>
      )}
      {data.weights.length > 0 && (
        <p className="wrap-anywhere">
          Class weights ·{" "}
          {data.weights
            .map(([label, w]) => label + " × " + w.toFixed(3))
            .join(", ")}
        </p>
      )}
      <p className="text-xs text-subtle">
        First eight rows of each result. Values are limited to 120 characters.
        Row removal and sampling can change row order.
      </p>
    </Card>
  );
}

function HistoryPanel({
  load,
  busy,
}: {
  load: (config: Config, name: string) => void;
  busy: boolean;
}) {
  const { base, key } = useScope();
  const [offset, setOffset] = useState(0);
  const query = useQuery({
    queryKey: [...key, "recipes", offset],
    queryFn: () => api(base + "/recipes/history?offset=" + offset, history),
  });
  return (
    <Card>
      <h2 className="flex gap-2 items-center text-base font-semibold">
        <History size={18} className="text-accent" />
        Saved pipelines
      </h2>
      <p className="text-xs text-subtle mt-2">
        Project history · Load a revision to reuse its steps on this version.
        Check that column names match.
      </p>
      {query.error ? (
        <ErrorState
          message={query.error.message}
          retry={() => void query.refetch()}
        />
      ) : !query.data ? (
        <Skeleton className="h-16" />
      ) : (
        <>
          {!query.data.items.length && (
            <p className="mt-4 text-subtle">No saved pipelines yet.</p>
          )}
          <ul className="divide-y mt-3 max-h-96 overflow-auto">
            {query.data.items.map((item) => (
              <li className="flex items-center gap-2 py-3" key={item.id}>
                <div className="min-w-0 flex-1">
                  <h3 className="font-medium wrap-anywhere">{item.name}</h3>
                  <p className="text-xs text-subtle wrap-anywhere mt-1">
                    {item.dataset} · v{item.number} ·{" "}
                    {item.config.mode === "explore" ? "Cleaning" : "Predictive"}
                    <br />
                    {new Date(item.created_at).toLocaleString()} ·{" "}
                    {item.config.steps.length} steps
                  </p>
                </div>
                <Button
                  variant="outline"
                  disabled={busy}
                  onClick={() => load(item.config, item.name)}
                >
                  Load
                </Button>
              </li>
            ))}
          </ul>
          {(offset > 0 || query.data.more) && (
            <div className="flex justify-between">
              <Button
                variant="ghost"
                disabled={!offset}
                onClick={() => setOffset(offset - 20)}
              >
                Newer
              </Button>
              <Button
                variant="ghost"
                disabled={!query.data.more}
                onClick={() => setOffset(offset + 20)}
              >
                Older
              </Button>
            </div>
          )}
        </>
      )}
    </Card>
  );
}

function Builder({ info }: { info: Detail }) {
  const { path, key, cache } = useScope();
  const source = info.selected;
  const root = path + "/versions/" + source.id + "/preprocessing";
  const [timeline, setTimeline] = useState<Timeline>({
    past: [],
    current: initial,
    future: [],
  });
  const c = timeline.current;
  const [name, setName] = useState("Pipeline 1");
  const [result, setResult] = useState<Comparison>();
  const [advice, setAdvice] = useState<string[]>([]);
  const [storedId, setStoredId] = useState("");
  const [published, setPublished] = useState<{
    version_id: string;
    number: number;
  }>();
  const [generated, setGenerated] = useState<string[]>([]);
  const names = info.columns.map((col) => col.name);
  function change(next: Config | "undo" | "redo") {
    if (typeof next !== "string" && next.mode !== c.mode) setGenerated([]);
    setTimeline(edit(timeline, next));
    setResult(undefined);
    setStoredId("");
    setPublished(undefined);
    setAdvice([]);
    action.reset();
  }
  function show(data: Comparison) {
    setResult(data);
    setGenerated(data.after.columns.filter((n) => !names.includes(n)));
  }
  const action = useMutation({
    mutationFn: async (
      kind: "auto" | "preview" | "save" | "apply" | "download",
    ) => {
      if (kind === "auto") {
        const plan = await api(
          root + "/inspect?action=suggest",
          suggestions,
          "POST",
          { ...c, steps: [] },
        );
        if (plan.steps.length) change({ ...c, steps: plan.steps });
        setAdvice(
          plan.reasons.length
            ? plan.reasons.map((r, i) => titles[plan.steps[i].op] + " · " + r)
            : [
                "No automatic changes recommended. Add a manual step if needed.",
              ],
        );
      } else if (kind === "preview") {
        show(await api(root + "/inspect", comparison, "POST", c));
      } else if (kind === "save") {
        const response = await api(root + "/save", stored, "POST", {
          name: name.trim(),
          config: c,
        });
        show(response.comparison);
        setStoredId(response.recipe.id);
        await cache.invalidateQueries({ queryKey: [...key, "recipes"] });
        notify.success("Pipeline saved to project history");
      } else if (kind === "apply") {
        const output = await api(root + "/apply/" + storedId, saved, "POST");
        setPublished(output);
        void cache.invalidateQueries({ queryKey: key });
        notify.success("Cleaned version " + output.number + " created");
      } else if (published) {
        await downloadFile(
          path + "/versions/" + published.version_id + "/download",
          "cleaned-v" + published.number + ".parquet",
        );
      }
    },
  });
  const busy = action.isPending;
  const predictive = c.mode === "predict";
  const blocked = predictive && (!c.target || source.source === "clean");
  const invalid =
    blocked ||
    !c.steps.some((s) => s.enabled) ||
    c.steps.some(
      (s) =>
        s.enabled &&
        (!allowed(s.op, c) || (s.op === "drop_columns" && !s.columns.length)),
    );
  return (
    <div className="space-y-5 text-sm">
      <fieldset disabled={busy} className="min-w-0 space-y-5">
        <Card>
          <Setup config={c} change={change} columns={names} />
          {predictive && source.source === "clean" && (
            <p role="alert" className="text-danger mt-4">
              Choose an original version. A cleaned copy may already contain
              statistics from held-out rows.
            </p>
          )}
        </Card>
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1.12fr)_minmax(0,1fr)] items-start">
          <div className="space-y-5 min-w-0">
            <Card id="pipeline" className="scroll-mt-24">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <h2 className="font-semibold text-base flex items-center gap-2">
                  <GitBranch size={18} className="text-accent" />
                  Pipeline steps
                </h2>
                <div className="flex">
                  <Button
                    size="icon"
                    variant="ghost"
                    aria-label="Undo"
                    disabled={!timeline.past.length}
                    onClick={() => change("undo")}
                  >
                    <Undo2 />
                  </Button>
                  <Button
                    size="icon"
                    variant="ghost"
                    aria-label="Redo"
                    disabled={!timeline.future.length}
                    onClick={() => change("redo")}
                  >
                    <Redo2 />
                  </Button>
                </div>
              </div>
              <div className="rounded-xl bg-accent/5 p-4 my-4">
                <Button
                  disabled={blocked}
                  variant="outline"
                  className="text-accent"
                  onClick={() => action.mutate("auto")}
                >
                  <Sparkles />
                  Auto configure
                </Button>
                <p className="text-xs text-subtle mt-2">
                  Replaces the current steps with recommendations from{" "}
                  {predictive ? "the training split" : "this version"}. You can
                  edit or undo the changes.
                </p>
                {advice.length > 0 && (
                  <ul className="mt-2 text-xs space-y-1" role="status">
                    {advice.map((r) => (
                      <li key={r}>{r}</li>
                    ))}
                  </ul>
                )}
              </div>
              <h3 className="text-sm font-medium">Add manually</h3>
              <Editor
                config={c}
                change={change}
                columns={[...names, ...generated]}
              />
              <div className="flex flex-wrap gap-3 items-center mt-5">
                <Button
                  disabled={invalid}
                  onClick={() => action.mutate("preview")}
                >
                  <ScanEye />
                  Preview changes
                </Button>
                <span className="text-xs text-subtle">
                  {c.steps.filter((s) => s.enabled).length} enabled
                </span>
              </div>
            </Card>
            <Card className="space-y-3">
              <h2 className="font-semibold text-base">Save pipeline</h2>
              <label className="grid gap-2">
                Pipeline name
                <input
                  className={control}
                  value={name}
                  maxLength={100}
                  onChange={(e) => setName(e.target.value)}
                />
              </label>
              <p className="text-xs text-subtle">
                Each save creates a new revision in project history.{" "}
                {predictive
                  ? "Refit this recipe on each training fold."
                  : "Publish a saved pipeline to create a new version."}
              </p>
              <div className="flex flex-wrap gap-2">
                <Button
                  disabled={invalid || !name.trim()}
                  variant="outline"
                  onClick={() => action.mutate("save")}
                >
                  <Save />
                  Save pipeline
                </Button>
                {!predictive && !published && (
                  <Button
                    disabled={!storedId}
                    onClick={() => action.mutate("apply")}
                  >
                    Create cleaned version
                    <ArrowRight />
                  </Button>
                )}
              </div>
              {published && (
                <div className="space-y-3">
                  <Link
                    className="text-accent flex items-center gap-2"
                    href={path + "/preview?version=" + published.version_id}
                  >
                    <CheckCircle2 size={16} />
                    View version {published.number}
                  </Link>
                  <Button
                    variant="outline"
                    onClick={() => action.mutate("download")}
                  >
                    <Download />
                    Download cleaned data
                  </Button>
                </div>
              )}
            </Card>
          </div>
          <div className="space-y-5 min-w-0">
            {result ? (
              <Compare data={result} />
            ) : (
              <Card className="space-y-4">
                <h2 className="font-semibold text-base">Before and after</h2>
                <div className="flex gap-6 items-center">
                  <div>
                    <div className="text-2xl font-semibold">
                      {source.row_count.toLocaleString()}
                    </div>
                    Source rows
                  </div>
                  <div>
                    <div className="text-2xl font-semibold">
                      {source.column_count}
                    </div>
                    Columns
                  </div>
                </div>
                <div className="p-5 rounded-xl bg-muted text-subtle">
                  Preview the pipeline to compare row counts, missing values and
                  transformed features.
                </div>
              </Card>
            )}
            <HistoryPanel
              busy={busy}
              load={(config, title) => {
                change(config);
                setName(title);
                setGenerated([]);
                document.getElementById("pipeline")?.scrollIntoView();
              }}
            />
          </div>
        </div>
      </fieldset>
      {(busy || action.error) && (
        <div className="sticky bottom-4 z-10 rounded-xl bg-card shadow-lg border p-4">
          {busy ? (
            <p role="status">Processing {action.variables}…</p>
          ) : (
            <div className="flex gap-3 items-center justify-between">
              <Failure error={action.error} />
              <Button variant="ghost" onClick={() => action.reset()}>
                Dismiss
              </Button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
export function Workspace() {
  const { key, path } = useScope();
  const selection = encodeURIComponent(useSearchParams().get("version") ?? "");
  const info = useQuery({
    queryKey: [...key, path, selection],
    queryFn: () =>
      api(path + (selection ? "?version=" + selection : ""), detail),
  });
  if (info.error)
    return (
      <ErrorState
        message={info.error.message}
        retry={() => void info.refetch()}
      />
    );
  if (!info.data) return <Skeleton className="h-60" />;
  const v = info.data.selected;
  return (
    <>
      <div className="flex flex-wrap justify-between gap-x-4 items-end">
        <div className="min-w-0">
          <Heading
            title="Preprocessing"
            href={path + "/preview?version=" + v.id}
            back="Dataset preview"
            subtitle={
              info.data.name + " · Version " + v.number + " · " + v.source
            }
          />
        </div>
        <select
          className={control + " mb-7"}
          aria-label="Source version"
          value={v.id}
          onChange={(e) =>
            window.history.replaceState(null, "", "?version=" + e.target.value)
          }
        >
          {info.data.versions.map((version) => (
            <option key={version.id} value={version.id}>
              Version {version.number} · {version.source}
            </option>
          ))}
        </select>
      </div>
      <Builder key={v.id} info={info.data} />
    </>
  );
}
