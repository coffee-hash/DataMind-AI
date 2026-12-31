"use client";
import Link from "next/link";
import { useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Trophy } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, Skeleton, Table } from "@/components/ui/primitives";
import { api } from "@/lib/api/client";
import {
  Heading,
  Failure,
  control,
  bytes,
  detail,
  useScope,
} from "@/features/datasets/shared";
import { active, useTraining, type History } from "./runs";
import {
  evaluation,
  fmt,
  indicator,
  lower,
  rank,
  type EvaluationData,
} from "./metrics";
import { Epochs } from "./epochs";
import { Diagnostics, Plot } from "./plots";

const field = control + " block w-full mt-2";
const grid = "grid gap-4 md:grid-cols-2";
type Run = History["jobs"][number];
const label = (r: Run) =>
  new Date(r.created).toLocaleString() +
  " · " +
  r.config.task +
  " · " +
  (r.config.target ?? "Clusters") +
  " · " +
  r.state;

export function Evaluation() {
  const { path, key } = useScope();
  const params = useSearchParams();
  const version = params.get("version");
  const info = useQuery({
    queryKey: [...key, path, "evaluate", version],
    queryFn: () =>
      api(
        path + (version ? "?version=" + encodeURIComponent(version) : ""),
        detail,
      ),
  });
  if (info.error) return <Failure error={info.error} />;
  if (!info.data) return <Skeleton className="h-80" />;
  const v = info.data.selected;
  return (
    <>
      <Heading
        title="Model evaluation"
        subtitle={
          info.data.name +
          " · v" +
          v.number +
          " · Compare candidates on identical validation folds."
        }
        href={path + "/train?version=" + v.id}
        back="AutoML Studio"
      />
      <Workspace
        key={v.id}
        url={path + "/versions/" + v.id + "/training"}
        initial={params.get("job") ?? ""}
      />
    </>
  );
}

function Workspace({ url, initial }: { url: string; initial: string }) {
  const { key, router, cache, path } = useScope();
  const params = useSearchParams();
  const [id, select] = useState(initial);

  const { query, start, cancel } = useTraining(url, key, (next) => {
    select(next);
    const search = new URLSearchParams(params);
    search.set("job", next);
    router.replace(path + "/evaluate?" + search.toString(), { scroll: false });
  });
  const jobs = query.data?.jobs ?? [];
  const item = jobs.find((j) => j.id === id) ?? jobs[0];
  const ref = item?.config.source_job;
  const comparison = !!ref || !!item?.config.network;
  const source = item?.config.network
    ? undefined
    : (jobs.find((j) => j.id === ref) ?? (!ref ? item : undefined));
  const endpoint = url + "/" + item?.id;
  const resultKey = [...key, endpoint, "details"];
  const report = useQuery({
    queryKey: resultKey,
    queryFn: () => api(endpoint, evaluation),
    enabled: comparison && !active(item?.state),
  });
  const save = useMutation({
    mutationFn: (model: string) =>
      api(endpoint + "/select/" + model, evaluation, "POST"),
    onSuccess: (data) =>
      cache.setQueryData([...key, url + "/" + data.id, "details"], data),
  });
  if (query.error) return <Failure error={query.error} />;
  if (!query.data) return <Skeleton className="h-80" />;
  if (!item)
    return (
      <Card>Train a model in AutoML Studio to start comparing results.</Card>
    );
  const busy = active(jobs[0]?.state) || start.isPending;
  return (
    <div className="space-y-5">
      <Card className="space-y-4">
        <label className="font-semibold">
          Run history
          <select
            className={field}
            value={item.id}
            onChange={(e) => {
              const next = e.target.value;
              select(next);
              const search = new URLSearchParams(params);
              search.set("job", next);
              router.replace(path + "/evaluate?" + search.toString(), {
                scroll: false,
              });
            }}
          >
            {jobs.map((j) => (
              <option value={j.id} key={j.id}>
                {j.config.network
                  ? j.config.network.architecture
                  : j.config.source_job
                    ? "Evaluation"
                    : "Training"}{" "}
                · {label(j)}
              </option>
            ))}
          </select>
        </label>
        {active(item.state) && (
          <>
            <progress max={100} value={item.progress} className="w-full" />
            <div role="status">
              {item.stage} · {item.progress}%
            </div>
            <Button
              variant="outline"
              disabled={cancel.isPending}
              onClick={() => cancel.mutate(item.id)}
            >
              Cancel run
            </Button>
          </>
        )}
        {!active(item.state) && item.state !== "completed" && (
          <p role="alert">{item.stage}</p>
        )}
        <Failure
          error={cancel.error ?? start.error ?? report.error ?? save.error}
        />
        {source?.state === "completed" && (
          <details open={!ref} key={item.id}>
            <summary className="font-semibold cursor-pointer text-accent">
              Evaluation and optimization settings
            </summary>
            <form
              className="space-y-5 mt-4 text-sm"
              onSubmit={(e) => {
                e.preventDefault();
                const values = new FormData(e.currentTarget);
                start.mutate({
                  source: source.id,
                  plan: {
                    method: values.get("method"),
                    tune: values.getAll("tune"),
                    trials: Number(values.get("trials")),
                    seconds: Number(values.get("seconds")),
                  },
                });
              }}
            >
              <p className="text-subtle">
                {label(source)} · {source.config.folds} folds ·{" "}
                {source.config.metric}. All original candidates are evaluated.
                Check models to also tune them.
              </p>
              <div className={grid}>
                {source.results
                  .filter(
                    (r) =>
                      !r.error &&
                      source.config.algorithms.includes(r.algorithm),
                  )
                  .map((r) => (
                    <label key={r.id}>
                      <input type="checkbox" name="tune" value={r.algorithm} />{" "}
                      Tune {r.algorithm}
                    </label>
                  ))}
              </div>
              <div className="grid gap-4 md:grid-cols-3">
                <label>
                  Search method
                  <select name="method" className={field}>
                    <option value="grid">GridSearchCV</option>
                    <option value="random">RandomizedSearchCV</option>
                    <option value="optuna">Optuna</option>
                  </select>
                </label>
                <label>
                  Trial cap per model
                  <input
                    className={field}
                    name="trials"
                    type="number"
                    min={1}
                    max={30}
                    defaultValue={5}
                    required
                  />
                </label>
                <label>
                  Run limit in seconds
                  <input
                    className={field}
                    name="seconds"
                    type="number"
                    min={5}
                    max={1800}
                    defaultValue={180}
                    required
                  />
                </label>
              </div>
              <p className="text-subtle">
                Trials stop at the size of the search space. The time limit
                covers evaluation, search and refitting. Test scores are
                excluded.
              </p>
              <Button disabled={busy}>Run evaluation</Button>
            </form>
          </details>
        )}
      </Card>
      {comparison &&
        !active(item.state) &&
        (report.data ? (
          <>
            {report.data.selected && (
              <Link
                className="text-accent font-medium"
                href={
                  path +
                  "/predict?version=" +
                  url.split("/").at(-2) +
                  "&model=" +
                  report.data.selected
                }
              >
                Open Prediction Playground
              </Link>
            )}
            <Board
              key={item.id}
              data={report.data}
              saving={save.isPending}
              save={save.mutate}
            />
          </>
        ) : (
          !report.error && <Skeleton className="h-80" />
        ))}
    </div>
  );
}

function Board({
  data,
  save,
  saving,
}: {
  data: EvaluationData;
  save: (id: string) => void;
  saving: boolean;
}) {
  const objective = data.config.metric;
  const [metric, setMetric] = useState(objective);
  const [ids, pick] = useState<string[] | null>(null);
  const rows = rank(data.results, metric);
  const winner = rows[0];
  const available = rows.filter((r) => r.report);
  const selected = ids ?? available.slice(0, 2).map((r) => r.id);
  const pair = available.filter((r) => selected.includes(r.id));
  const metrics = Array.from(
    new Set(available.flatMap((r) => Object.keys(r.report!.metrics))),
  );
  const baseline = rows.find((r) => r.algorithm.endsWith("baseline"));
  const chosen = rows.find((r) => r.id === data.selected);
  if (!winner?.report)
    return (
      <Card>
        No successful candidates. Check the run status and preprocessing
        settings.
      </Card>
    );
  return (
    <>
      <div className={grid}>
        <Card className="bg-blue-500/5 border-blue-500/25 space-y-2">
          <div className="text-accent font-semibold flex gap-2">
            <Trophy size={19} />
            Best by validation
          </div>
          <h2 className="text-2xl font-semibold">{winner.algorithm}</h2>
          <p>
            {fmt(winner.report.metrics[metric])} · {metric} ·{" "}
            {lower(metric) ? "Lower" : "Higher"} is better
          </p>
          <p className="text-xs text-subtle">
            Among models with this metric. Search objective · {objective}.
            Tuning on these folds may inflate validation performance.
          </p>
        </Card>
        <Card className="space-y-3">
          <label className="font-semibold">
            Rank by
            <select
              className={field}
              value={metric}
              onChange={(e) => {
                setMetric(e.target.value);
                pick(null);
              }}
            >
              {metrics.map((m) => (
                <option key={m}>{m}</option>
              ))}
            </select>
          </label>
          <p className="text-sm" role="status">
            {chosen
              ? "Final model · " + chosen.algorithm
              : "No final model selected"}
          </p>
        </Card>
      </div>
      <Card className="space-y-4">
        <h2 className="text-xl font-semibold">Model leaderboard</h2>
        <p className="text-sm text-subtle">
          Choose up to two rows. Training measures the final development fit.
          Total includes search and validation. Latency measures batch
          prediction per row, including transformations.
        </p>
        <Table>
          <thead>
            <tr>
              {[
                "Compare",
                "Model",
                metric + " · CV",
                "Training (s)",
                "Total (s)",
                "ms / row",
                "Size",
                "Status",
                "Final",
              ].map((h) => (
                <th key={h}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td>
                  <input
                    aria-label={"Compare " + r.algorithm}
                    type="checkbox"
                    checked={selected.includes(r.id)}
                    disabled={
                      !r.report ||
                      (!selected.includes(r.id) && selected.length === 2)
                    }
                    onChange={(e) =>
                      pick(
                        e.target.checked
                          ? [...selected, r.id]
                          : selected.filter((id) => id !== r.id),
                      )
                    }
                  />
                </td>
                <td className="min-w-44 font-medium">
                  {r.algorithm}
                  {r.report && (
                    <details className="font-normal text-xs text-subtle mt-2">
                      <summary>Hyperparameters</summary>
                      <pre className="whitespace-pre-wrap wrap-anywhere">
                        {JSON.stringify(r.report.params, null, 2)}
                      </pre>
                    </details>
                  )}
                </td>
                <td className="font-semibold tabular-nums">
                  {fmt(r.report?.metrics[metric])}
                </td>
                <td>{fmt(r.report?.fit_seconds)}</td>
                <td>{r.duration.toFixed(2)}</td>
                <td>{fmt(r.report?.latency)}</td>
                <td>{r.report ? bytes(r.report.size) : "—"}</td>
                <td>{r.error ?? "Complete"}</td>
                <td>
                  {r.report && (
                    <Button
                      size="default"
                      variant={r.id === data.selected ? "default" : "outline"}
                      aria-label={"Select " + r.algorithm}
                      disabled={
                        saving ||
                        data.state !== "completed" ||
                        r.id === data.selected
                      }
                      onClick={() => save(r.id)}
                    >
                      {r.id === data.selected ? "Selected" : "Select"}
                    </Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </Table>
        <p className="text-xs text-subtle">
          Selecting a model records the fitted artifact for this evaluation. It
          does not score the test set. A dash means the metric was unavailable
          on one or more folds.
        </p>
      </Card>
      {data.epochs?.length && data.config.network ? (
        <Epochs rows={data.epochs} max={data.config.network.epochs} />
      ) : null}
      <History data={data} />
      {pair.length > 0 && (
        <Card className="space-y-3">
          <h2 className="text-xl font-semibold">Performance comparison</h2>
          <Table>
            <thead>
              <tr>
                <th>Validation metric</th>
                {pair.map((r) => (
                  <th key={r.id}>{r.algorithm}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {metrics.map((m) => (
                <tr key={m}>
                  <td>
                    {m} · {lower(m) ? "lower" : "higher"}
                  </td>
                  {pair.map((r) => (
                    <td key={r.id}>{fmt(r.report?.metrics[m])}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </Table>
          <p className="text-xs text-subtle">
            {["binary", "multiclass"].includes(data.config.task)
              ? "Precision, recall, F1 and ROC-AUC use macro averaging. Log loss requires probabilities. Curves use the positive class or up to five classes vs the rest."
              : data.config.task === "forecast"
                ? "MAPE requires nonzero actual values in every validation fold."
                : data.config.task === "clustering"
                  ? "Noise is excluded. DBSCAN and agglomerative models use nearest-neighbor assignment."
                  : "Residuals equal actual minus prediction."}
          </p>
          {pair.map((r) => {
            const flag = indicator(r, baseline, objective);
            return (
              flag && (
                <p className="text-sm" key={r.id}>
                  {r.algorithm} · {flag}
                </p>
              )
            );
          })}
        </Card>
      )}
      {pair.map((r) => (
        <Diagnostics key={r.id} row={r} metric={objective} />
      ))}
    </>
  );
}

function History({ data }: { data: EvaluationData }) {
  if (!data.trials.length) return null;
  const names = Array.from(new Set(data.trials.map((t) => t.algorithm)));
  return (
    <Card className="space-y-4">
      <h2 className="text-xl font-semibold">Optimization history</h2>
      {data.config.review && (
        <p className="text-sm text-subtle">
          {
            {
              grid: "GridSearchCV",
              random: "RandomizedSearchCV",
              optuna: "Optuna",
            }[data.config.review.method]
          }{" "}
          · Up to {data.config.review.trials} trials per model ·{" "}
          {data.config.review.seconds}s budget · {data.config.folds} folds
        </p>
      )}
      <div className={grid}>
        {names.map((n) => {
          const trials = data.trials
            .filter((t) => t.algorithm === n && t.score !== null)
            .sort((a, b) => Number(a.value) - Number(b.value));
          if (!trials.length) return null;
          return (
            <Plot
              key={n}
              title={n + " · validation curve"}
              x={trials[0].parameter}
              y={data.config.metric}
              traces={[
                {
                  type: "scatter",
                  mode: "lines+markers",
                  x: trials.map((t) => Number(t.value)),
                  y: trials.map((t) => t.score),
                },
              ]}
            />
          );
        })}
      </div>
      <details>
        <summary>View {data.trials.length} trials in run order</summary>
        <Table>
          <thead>
            <tr>
              <th>Model</th>
              <th>Parameter</th>
              <th>Value</th>
              <th>{data.config.metric}</th>
            </tr>
          </thead>
          <tbody>
            {data.trials.map((t, i) => (
              <tr key={i}>
                <td>{t.algorithm}</td>
                <td>{t.parameter}</td>
                <td>{String(t.value)}</td>
                <td>{t.score === null ? "Failed or pruned" : fmt(t.score)}</td>
              </tr>
            ))}
          </tbody>
        </Table>
      </details>
    </Card>
  );
}
