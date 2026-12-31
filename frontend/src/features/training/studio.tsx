"use client";
import Link from "next/link";
import { Builder } from "./builder";
import { networkPlan } from "./network";
import { useState } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Play } from "lucide-react";
import { api } from "@/lib/api/client";
import { Button } from "@/components/ui/button";
import { Card, Skeleton } from "@/components/ui/primitives";
import {
  Heading,
  control,
  detail,
  Failure,
  useHub,
  useScope,
  dimensions,
  type Detail,
} from "@/features/datasets/shared";
import { result } from "@/features/profiling/report";
import { active, Runs, useTraining } from "./runs";

const choices: Record<string, string> = {
  binary: "Binary classification",
  multiclass: "Multiclass classification",
  regression: "Regression",
  clustering: "Clustering",
  forecast: "Time-series forecasting",
};
const field = control + " w-full mt-1";
const grid = "grid gap-4 sm:grid-cols-2 text-sm";
const section = "space-y-3 border-t pt-5 [&_h2]:font-semibold";
export function Studio({ deep = false }: { deep?: boolean }) {
  const route = deep ? "/deep" : "/train";
  const { base, key, path, list, router } = useHub();
  const version = useSearchParams().get("version");
  const info = useQuery({
    queryKey: [...key, path, version, "training"],
    queryFn: () =>
      api(
        path + (version ? "?version=" + encodeURIComponent(version) : ""),
        detail,
      ),
  });
  const d = info.data;
  if (info.error || list.error)
    return <Failure error={info.error ?? list.error} />;
  if (!d || !list.data) return <Skeleton className="h-80" />;
  return (
    <>
      <Heading
        title={deep ? "Deep Learning Studio" : "AutoML Studio"}
        subtitle={
          deep
            ? "Build a PyTorch network and compare validation results on matching folds."
            : "Compare models on the same folds and evaluate the winner on unseen rows."
        }
        href={base}
      />
      <Button variant="outline" className="mb-5" asChild>
        <Link
          href={
            path + (deep ? "/train" : "/deep") + "?version=" + d.selected.id
          }
        >
          {deep ? "AutoML Studio" : "Deep Learning Studio"}
        </Link>
      </Button>
      <Card className="mb-5 space-y-3">
        <h2 className="font-semibold">01 · Training data</h2>
        <div className={grid}>
          <label>
            Dataset
            <select
              className={field}
              value={d.id}
              onChange={(e) => router.push(base + "/" + e.target.value + route)}
            >
              {list.data.items.map((i) => (
                <option value={i.id} key={i.id}>
                  {i.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Dataset version
            <select
              className={field}
              value={d.selected.id}
              onChange={(e) =>
                router.push(path + route + "?version=" + e.target.value)
              }
            >
              {d.versions.map((v) => (
                <option key={v.id} value={v.id}>
                  v{v.number} · {v.source} · {dimensions(v)}
                </option>
              ))}
            </select>
          </label>
        </div>
      </Card>
      {d.selected.source === "clean" ? (
        <Card>
          Select an original version and apply its saved recipe within each
          fold.
        </Card>
      ) : (
        <Wizard deep={deep} key={d.selected.id} data={d} />
      )}
    </>
  );
}

function Wizard({ data, deep }: { data: Detail; deep: boolean }) {
  const { key, path } = useScope();
  const prefix = path + "/versions/" + data.selected.id;
  const profile = useQuery({
    queryKey: [...key, prefix + "/profile"],
    queryFn: () => api(prefix + "/profile", result, "POST", {}),
    retry: false,
  });
  const [id, select] = useState("");
  const { query, start, cancel } = useTraining(
    prefix + "/training",
    key,
    select,
  );
  const [target, setTarget] = useState("");
  const [override, change] = useState("");
  const [excluded, exclude] = useState<string[]>([]);
  const [models, choose] = useState<string[] | null>(null);
  const cols = data.columns.map((c) => c.name);
  const attributes = profile.data?.report.columns;
  const y = attributes?.find((c) => c.name === target);
  const date = attributes?.find(
    (c) => c.name !== target && c.semantic.includes("date"),
  )?.name;
  const suggested = !target
    ? "clustering"
    : y?.distinct === 2
      ? "binary"
      : y && (!y.numbers || (y.distinct <= 20 && y.distinct <= y.valid / 4))
        ? "multiclass"
        : date
          ? "forecast"
          : "regression";
  const task = override || suggested;
  const forecast = task === "forecast";
  const available = cols.filter((c) => c !== target);
  const features = available.filter((c) => !excluded.includes(c));
  const history = query.data;
  if (query.error) return <Failure error={query.error} />;
  if (!history) return <Skeleton className="h-96" />;
  const algorithms = history.algorithms[task];
  const selected = models ?? (deep ? [] : algorithms.slice(0, 2));
  const busy = active(history.jobs[0]?.state) || start.isPending;
  const settings: [string, string, number, number, number][] = [
    ["Test share (%)", "test_percent", 20, 10, 40],
    ["Validation folds", "folds", 3, 2, 10],
    ["Random seed", "seed", 42, 0, 2147483647],
    ["Time limit (seconds)", "seconds", 120, 5, 1800],
  ];
  if (task === "clustering")
    settings.push(["Clusters (except DBSCAN)", "clusters", 3, 2, 30]);
  return (
    <div className="grid gap-5 xl:grid-cols-2 items-start">
      <Card className="min-w-0">
        <form
          className="space-y-6"
          onSubmit={(e) => {
            e.preventDefault();
            const values = new FormData(e.currentTarget);
            start.mutate({
              plan: {
                task,
                target: target || null,
                features: forecast ? [] : features,
                algorithms: selected,
                ...(deep ? { network: networkPlan(values) } : {}),
                time: values.get("time"),
                metric: values.get("metric"),
                recipe_id: values.get("recipe") || null,
                ...Object.fromEntries(
                  settings.map(([, name]) => [name, Number(values.get(name))]),
                ),
              },
            });
          }}
        >
          <div className={grid}>
            <label className="font-semibold">
              02 · Target column
              <select
                className={field}
                required={deep}
                value={target}
                onChange={(e) => {
                  setTarget(e.target.value);
                  change("");
                  choose(null);
                  exclude([]);
                }}
              >
                <option value="">
                  {deep ? "Choose a target" : "No target · clustering"}
                </option>
                {cols.map((c) => (
                  <option key={c}>{c}</option>
                ))}
              </select>
            </label>
            <label className="font-semibold">
              03 · Problem type
              <select
                className={field}
                disabled={deep && !target}
                value={task}
                onChange={(e) => {
                  change(e.target.value);
                  choose(null);
                }}
              >
                {Object.entries(choices).map(([value, name]) => (
                  <option
                    key={value}
                    value={value}
                    disabled={!!target === (value === "clustering")}
                  >
                    {deep && !target ? "Select target" : name}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <p className="text-sm text-accent">
            {profile.isPending
              ? "Analyzing column types…"
              : profile.error
                ? "Profile unavailable. Select the problem type manually."
                : deep && !target
                  ? "Choose a target to configure the network."
                  : "Suggested · " +
                    choices[suggested] +
                    (y ? " · " + y.distinct + " distinct values" : "")}
          </p>
          <div className={section}>
            <h2>
              04 ·{" "}
              {forecast
                ? "Time order"
                : "Features · " + features.length + " selected"}
            </h2>
            {forecast ? (
              <label className="text-sm">
                Unique time column
                <select
                  name="time"
                  required
                  className={field}
                  key={target + date}
                  defaultValue={date}
                >
                  {available.map((c) => (
                    <option key={c}>{c}</option>
                  ))}
                </select>
                Univariate forecast using past targets only. Use evenly spaced
                observations.
              </label>
            ) : (
              <>
                <div className="flex gap-4 text-sm text-accent">
                  <button type="button" onClick={() => exclude([])}>
                    Select all
                  </button>
                  <button type="button" onClick={() => exclude(available)}>
                    Clear
                  </button>
                </div>
                <div className={grid + " max-h-52 overflow-auto"}>
                  {available.map((c) => (
                    <label key={c} className="wrap-anywhere">
                      <input
                        type="checkbox"
                        checked={!excluded.includes(c)}
                        onChange={(e) =>
                          exclude(
                            e.target.checked
                              ? excluded.filter((x) => x !== c)
                              : [...excluded, c],
                          )
                        }
                      />{" "}
                      {c}
                    </label>
                  ))}
                </div>
                <label className="text-sm block">
                  Preprocessing
                  <select className={field} name="recipe" key={task + target}>
                    <option value="">Automatic · fit inside each fold</option>
                    {history.recipes.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.name}
                      </option>
                    ))}
                  </select>
                </label>
                <p className="text-xs text-subtle">
                  Exclude identifiers, grouping keys and information unavailable
                  at prediction time. Select up to 256 features.
                </p>
              </>
            )}
          </div>
          {deep && target && (
            <Builder key={task} task={task} classes={y?.distinct} />
          )}
          {(!deep || target) && (
            <div className={section}>
              <h2>{deep ? "Optional comparison models" : "05 · Algorithms"}</h2>
              <div className={grid}>
                {algorithms.map((a) => (
                  <label key={a}>
                    <input
                      type="checkbox"
                      checked={selected.includes(a)}
                      onChange={(e) =>
                        choose(
                          e.target.checked
                            ? [...selected, a]
                            : selected.filter((m) => m !== a),
                        )
                      }
                    />{" "}
                    {a}
                  </label>
                ))}
              </div>
              <p className="text-sm text-subtle">
                {task === "clustering"
                  ? "DBSCAN and agglomerative clustering assign unseen points by nearest training example. Noise is excluded."
                  : (forecast
                      ? "Naive"
                      : task === "regression"
                        ? "Mean"
                        : "Majority") + " baseline included automatically."}
              </p>
            </div>
          )}
          <div className={section}>
            <h2>06 · Evaluation settings</h2>
            <div className={grid}>
              <label>
                Evaluation metric
                <select name="metric" className={field} key={task}>
                  {history.metrics[task].map((m) => (
                    <option key={m}>{m}</option>
                  ))}
                </select>
              </label>
              {settings.map(([label, name, value, min, max]) => (
                <label key={name}>
                  {label}
                  <input
                    required
                    className={field}
                    type="number"
                    name={name}
                    min={min}
                    max={max}
                    defaultValue={value}
                  />
                </label>
              ))}
            </div>
          </div>
          <Failure error={start.error} />
          <Button
            className="w-full"
            disabled={
              (deep && !target) ||
              busy ||
              profile.isPending ||
              (!forecast &&
                ((!deep && !selected.length) ||
                  !features.length ||
                  features.length > 256))
            }
          >
            <Play />{" "}
            {busy
              ? "Training in progress"
              : deep
                ? "Train network"
                : "Start training"}
          </Button>
        </form>
      </Card>
      <Runs
        evaluatePath={path + "/evaluate?version=" + data.selected.id}
        jobs={history.jobs}
        id={id}
        select={select}
        cancel={cancel}
      />
    </div>
  );
}
