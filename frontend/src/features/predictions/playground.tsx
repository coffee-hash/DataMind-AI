"use client";
import { useId, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useQuery, useMutation } from "@tanstack/react-query";
import { Card, Skeleton } from "@/components/ui/primitives";
import { Button } from "@/components/ui/button";
import {
  Heading,
  Failure,
  control,
  detail,
  useScope,
} from "@/features/datasets/shared";
import { api, uploadFile } from "@/lib/api/client";
import {
  catalog,
  defaults,
  history,
  result,
  schema,
  type Row,
  type Schema,
} from "./contracts";
import { DownloadButton, Results } from "./results";

const input = control + " w-full mt-1";
export function Playground() {
  const { path, key, router } = useScope();
  const params = useSearchParams(),
    version = params.get("version");
  const info = useQuery({
    queryKey: [...key, path, "predict", version],
    queryFn: () =>
      api(
        path + (version ? "?version=" + encodeURIComponent(version) : ""),
        detail,
      ),
  });
  const v = info.data?.selected;
  const root = path + "/versions/" + v?.id + "/predictions";
  const list = useQuery({
    queryKey: [...key, root],
    enabled: !!v,
    queryFn: () => api(root, catalog),
  });
  if (info.error || list.error)
    return <Failure error={info.error ?? list.error} />;
  if (!info.data || !v || !list.data) return <Skeleton className="h-72" />;
  const models = list.data.models;
  const selected =
    models.find((m) => m.id === params.get("model")) ??
    models.find((m) => m.registered && m.selected) ??
    models.find((m) => m.registered) ??
    models[0];
  const url = root + "/" + selected?.id;
  return (
    <>
      <Heading
        title="Prediction Playground"
        subtitle={
          info.data.name +
          " · Explore predictions using saved preprocessing and model weights."
        }
        href={path + "/evaluate?version=" + v.id}
        back="Evaluation"
      />
      <div className="space-y-5 min-w-0">
        <Card className="flex flex-wrap items-end gap-4">
          <label className="text-sm font-medium">
            Dataset version
            <select
              className={input}
              value={v.id}
              onChange={(e) =>
                router.replace(path + "/predict?version=" + e.target.value)
              }
            >
              {info.data.versions.map((i) => (
                <option key={i.id} value={i.id}>
                  Version {i.number}
                </option>
              ))}
            </select>
          </label>
          {selected ? (
            <>
              <label className="min-w-0 grow basis-64 text-sm font-medium">
                Trained model
                <select
                  className={input}
                  value={selected.id}
                  onChange={(e) =>
                    router.replace(
                      path +
                        "/predict?version=" +
                        v.id +
                        "&model=" +
                        e.target.value,
                    )
                  }
                >
                  {models.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.selected ? "★ " : ""}
                      {m.algorithm} · {m.task} · {m.target ?? "Clusters"} ·{" "}
                      {new Date(m.created).toLocaleString()} ·{" "}
                      {m.id.slice(0, 6)}
                    </option>
                  ))}
                </select>
              </label>
              {selected.registered ? (
                <DownloadButton
                  key={url}
                  url={url + "/download"}
                  name="model.zip"
                  title="Download model"
                />
              ) : (
                <p>Retrain this model to register its integrity checks.</p>
              )}
            </>
          ) : (
            <p>
              No trained models for this version.{" "}
              <Link
                className="text-accent"
                href={path + "/train?version=" + v.id}
              >
                Open AutoML Studio
              </Link>
            </p>
          )}
        </Card>
        {selected?.registered && (
          <Model key={url} url={url} forecast={selected.task === "forecast"} />
        )}
      </div>
    </>
  );
}
function Model({ url, forecast }: { url: string; forecast: boolean }) {
  const { key } = useScope();
  const query = useQuery({
    queryKey: [...key, url, "schema"],
    queryFn: () => api(url + "/schema", schema),
  });
  if (query.error) return <Failure error={query.error} />;
  if (!query.data) return <Skeleton className="h-72" />;
  return (
    <>
      <p className="text-sm text-subtle">
        {forecast
          ? "Horizon counts 1–365 steps from the end of the saved development series. Explanations compare horizons 1–16."
          : "Inputs start with sample development values. Blank fields are missing and require compatible preprocessing."}{" "}
        Inputs and results are saved in this project.
      </p>
      <Workspace url={url} spec={query.data} />
    </>
  );
}
const modes = [
  "Single prediction",
  "Bulk prediction",
  "Model explainability",
  "What-if simulator",
  "Prediction history",
] as const;
function Workspace({ url, spec }: { url: string; spec: Schema }) {
  const { key, cache } = useScope();
  const [mode, choose] = useState<number>(0);
  const [row, setRow] = useState(() => defaults(spec.fields)),
    [updated, setUpdated] = useState(row);
  const [label, setLabel] = useState(""),
    [feature, setFeature] = useState(""),
    [file, setFile] = useState<File>(),
    [progress, setProgress] = useState(0);
  const historyKey = [...key, url, "history"];
  const records = useQuery({
    queryKey: historyKey,
    queryFn: () => api(url + "/history", history),
    enabled: mode === 4,
  });
  const action = useMutation({
    mutationFn: async (id?: string) => {
      if (id) return api(url + "/history/" + id, result);
      if (mode === 1) {
        if (!file || file.size > 1048576)
          throw Error("Choose a CSV up to 1 MiB.");
        setProgress(0);
        return uploadFile(url + "/bulk", file, result, setProgress);
      }
      if (mode === 0) return api(url + "/run", result, "POST", { row });
      return api(url + "/explain", result, "POST", {
        row,
        updated: mode === 3 ? updated : undefined,
        label: label || null,
        feature: feature || null,
      });
    },
    onSuccess: (_, id) => {
      if (!id) void cache.invalidateQueries({ queryKey: historyKey });
    },
  });
  return (
    <>
      <nav className="flex flex-wrap gap-1" aria-label="Prediction tools">
        {modes.map((title, i) => (
          <Button
            key={title}
            disabled={action.isPending}
            variant={mode === i ? "default" : "ghost"}
            aria-pressed={mode === i}
            onClick={() => {
              if (i === mode) return;
              action.reset();
              choose(i);
              setFile(undefined);
              if (i === 3) setUpdated(row);
            }}
          >
            {title}
          </Button>
        ))}
      </nav>
      <Card>
        {mode === 4 ? (
          <div className="space-y-2">
            <h2 className="font-semibold">
              Recent predictions · up to 50 runs
            </h2>
            <Failure error={records.error} />
            {records.isPending && <Skeleton className="h-20" />}
            {records.data?.items.length === 0 && (
              <p>No predictions yet for this model.</p>
            )}
            {records.data?.items.map((item) => (
              <button
                className="flex flex-wrap justify-between gap-2 py-3 border-b w-full text-sm hover:text-accent"
                key={item.id}
                disabled={action.isPending}
                onClick={() => action.mutate(item.id)}
              >
                <span>
                  {item.mode} · {item.count} records
                </span>
                <span>{new Date(item.created).toLocaleString()} →</span>
              </button>
            ))}
          </div>
        ) : (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              action.mutate(undefined);
            }}
            onChange={() => action.reset()}
          >
            <fieldset disabled={action.isPending} className="space-y-5 min-w-0">
              {mode === 1 ? (
                <>
                  <p className="text-sm break-words">
                    UTF-8 CSV · 1 MiB · 1,000 rows maximum. Include exactly
                    these headers in any order.
                  </p>
                  <code className="block break-all">
                    {spec.fields
                      .map((f) => '"' + f.name.replaceAll('"', '""') + '"')
                      .join(",")}
                  </code>
                  <input
                    aria-label="Prediction CSV"
                    type="file"
                    accept=".csv"
                    required
                    className="max-w-full text-sm file:mr-3 file:bg-muted file:p-2"
                    onChange={(e) => setFile(e.target.files?.[0])}
                  />
                  {action.isPending && (
                    <progress
                      aria-label="Upload progress"
                      value={progress}
                      max={100}
                    />
                  )}
                </>
              ) : (
                <>
                  <Fields
                    title={mode === 3 ? "Original inputs" : "Model inputs"}
                    spec={spec}
                    values={row}
                    change={setRow}
                  />
                  {mode === 3 && (
                    <>
                      <Button
                        type="button"
                        variant="outline"
                        onClick={() => {
                          setUpdated(row);
                          action.reset();
                        }}
                      >
                        Copy original values
                      </Button>
                      <Fields
                        title="Updated inputs"
                        spec={spec}
                        values={updated}
                        change={setUpdated}
                      />
                    </>
                  )}
                  {mode >= 2 && (
                    <div className="grid gap-4 sm:grid-cols-2 text-sm border-t pt-4">
                      <label>
                        Dependence feature
                        <select
                          className={input}
                          value={feature}
                          onChange={(e) => setFeature(e.target.value)}
                        >
                          <option value="">Highest global importance</option>
                          {spec.fields.map((f) => (
                            <option key={f.name}>{f.name}</option>
                          ))}
                        </select>
                      </label>
                      {!!spec.classes.length && (
                        <label>
                          Class to explain
                          <select
                            className={input}
                            value={label}
                            onChange={(e) => setLabel(e.target.value)}
                          >
                            <option value="">Original predicted class</option>
                            {spec.classes.map((c) => (
                              <option key={c}>{c}</option>
                            ))}
                          </select>
                        </label>
                      )}
                    </div>
                  )}
                </>
              )}
              <Button type="submit">
                {
                  [
                    "Run prediction",
                    "Predict CSV",
                    "Explain prediction",
                    "Compare scenarios",
                  ][mode]
                }
              </Button>
            </fieldset>
          </form>
        )}
      </Card>
      {action.isPending && (
        <p role="status">Processing {modes[mode].toLowerCase()}…</p>
      )}
      <Failure error={action.error} />
      {action.data && (
        <Results key={action.data.id} data={action.data} url={url} />
      )}
    </>
  );
}
function Fields({
  title,
  spec,
  values,
  change,
}: {
  title: string;
  spec: Schema;
  values: Row;
  change: (v: Row) => void;
}) {
  const id = useId();
  return (
    <fieldset className="min-w-0">
      <legend className="font-semibold mb-4">{title}</legend>
      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {spec.fields.map(({ name, kind, examples }, i) => {
          const props = {
            className: input,
            value: String(values[name] ?? ""),
            onChange: (
              e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>,
            ) => change({ ...values, [name]: e.target.value || null }),
          };
          return (
            <label key={name} className="text-sm font-medium break-all">
              {name} <span className="text-subtle font-normal">· {kind}</span>
              {kind === "boolean" ? (
                <select {...props}>
                  <option value="">Missing</option>
                  <option>true</option>
                  <option>false</option>
                </select>
              ) : (
                <>
                  <input
                    {...props}
                    type={
                      ["number", "integer"].includes(kind) ? "number" : "text"
                    }
                    step={kind === "integer" ? 1 : "any"}
                    maxLength={2048}
                    list={id + i}
                  />
                  <datalist id={id + i}>
                    {examples.map((v, j) => (
                      <option key={j} value={String(v)} />
                    ))}
                  </datalist>
                </>
              )}
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}
