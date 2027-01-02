"use client";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import {
  CloudUpload,
  Database,
  ArrowRight,
  File,
  LoaderCircle,
} from "lucide-react";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Card, Skeleton } from "@/components/ui/primitives";
import { Field } from "@/components/ui/form";
import { ErrorState } from "@/components/feedback";
import { api, uploadFile } from "@/lib/api/client";
import {
  Heading,
  bytes,
  control,
  Failure,
  saved,
  useHub,
  useScope,
} from "./shared";
const inspected = z.union([saved, z.object({ choices: z.array(z.string()) })]);
export function Upload() {
  const { base, list, complete } = useHub();
  const [file, setFile] = useState(/** @type {File|undefined} */ (undefined));
  const [name, setName] = useState("");
  const initial = useSearchParams().get("dataset");
  const [existing, setExisting] = useState(initial ?? "");
  const [choices, setChoices] = useState([]);
  const [selection, setSelection] = useState("");
  const [progress, setProgress] = useState(0);
  const [drag, setDrag] = useState(false);
  const [problem, setProblem] = useState("");
  const upload = useMutation({
    mutationFn: () => {
      if (!file) throw new Error("Choose a file first.");
      setProgress(0);
      const params = new URLSearchParams();
      if (existing) params.set("dataset_id", existing);
      else params.set("name", name.trim());
      if (selection) params.set("selection", selection);
      return uploadFile(
        base + "/upload?" + params,
        file,
        inspected,
        setProgress,
      );
    },
    onSuccess: (data) => {
      if ("choices" in data) setChoices(data.choices);
      else complete(data);
    },
  });
  if (list.error)
    return (
      <ErrorState
        message={list.error.message}
        retry={() => void list.refetch()}
      />
    );
  if (!list.data) return <Skeleton className="h-60" />;
  const limit = list.data.limit_mb;
  function choose(candidate) {
    if (!candidate || upload.isPending) return;
    upload.reset();
    setChoices([]);
    setSelection("");
    setProgress(0);
    const error = !/\.(csv|xlsx|json|parquet|sqlite3?|db)$/i.test(
      candidate.name,
    )
      ? "Unsupported file type."
      : candidate.size === 0
        ? "Choose a nonempty file."
        : candidate.size > limit * 1048576
          ? "File exceeds " + limit + " MiB."
          : "";
    setProblem(error);
    setFile(error ? undefined : candidate);
    setName(candidate.name.replace(/\.[^.]+$/, "").slice(0, 100));
  }
  const sheet = file?.name.toLowerCase().endsWith(".xlsx");
  const inspect =
    file && /\.(xlsx|sqlite3?|db)$/i.test(file.name) && !choices.length;
  return (
    <div className="max-w-3xl">
      <Heading
        title="Upload dataset"
        href={base}
        subtitle="The original file is retained alongside a normalized Parquet copy."
      />
      <Card>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            upload.mutate();
          }}
        >
          <fieldset disabled={upload.isPending} className="grid gap-5 min-w-0">
            <label
              className={
                "relative flex flex-col text-center items-center rounded-xl p-8 border-2 border-dashed cursor-pointer focus-within:outline-2 focus-within:outline-accent " +
                (drag ? "border-accent bg-blue-500/10" : "bg-muted/50")
              }
              onDragOver={(e) => {
                e.preventDefault();
                setDrag(true);
              }}
              onDragLeave={() => setDrag(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDrag(false);
                choose(e.dataTransfer.files[0]);
              }}
            >
              <input
                type="file"
                aria-label="Choose dataset file"
                className="sr-only"
                accept=".csv,.json,.xlsx,.parquet,.db,.sqlite,.sqlite3"
                onChange={(e) => {
                  choose(e.target.files?.[0]);
                  e.target.value = "";
                }}
              />
              {file ? (
                <File size={34} className="text-accent" />
              ) : (
                <CloudUpload size={38} className="text-accent" />
              )}
              <span className="font-semibold mt-4 wrap-anywhere max-w-full">
                {file ? file.name : "Drop a file here"}
              </span>
              <span className="text-sm text-subtle mt-2">
                {file
                  ? bytes(file.size)
                  : "CSV, XLSX, JSON, Parquet or SQLite · Up to " +
                    limit +
                    " MiB"}
              </span>
              <span className="text-accent text-sm font-semibold mt-4">
                {file ? "Change file" : "Browse files"}
              </span>
            </label>
            {problem && (
              <p role="alert" className="text-sm text-danger">
                {problem}
              </p>
            )}
            {list.data.items.length > 0 && (
              <label className="grid gap-2 text-sm font-medium">
                Destination
                <select
                  className={control}
                  value={existing}
                  onChange={(e) => setExisting(e.target.value)}
                >
                  <option value="">New dataset</option>
                  {list.data.items.map((d) => (
                    <option key={d.id} value={d.id}>
                      Add version to {d.name} (v{d.latest.number})
                    </option>
                  ))}
                </select>
              </label>
            )}
            {!existing && (
              <Field
                label="Dataset name"
                required
                maxLength={100}
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            )}
            {choices.length > 0 && (
              <label className="grid gap-2 text-sm font-medium">
                {sheet ? "Excel sheet" : "SQLite table"}
                <select
                  className={control}
                  required
                  value={selection}
                  onChange={(e) => setSelection(e.target.value)}
                >
                  <option value="">Select a {sheet ? "sheet" : "table"}</option>
                  {choices.map((c) => (
                    <option key={c}>{c}</option>
                  ))}
                </select>
              </label>
            )}
            {upload.isPending && (
              <div role="status">
                <progress
                  value={progress}
                  max={100}
                  className="w-full accent-blue-600"
                />
                <p className="text-sm text-subtle">
                  {progress < 100
                    ? "Uploading · " + progress + "%"
                    : "Upload complete · Checking data…"}
                </p>
              </div>
            )}
            <Failure error={upload.error} />
            <Button
              disabled={
                !file ||
                (!existing && !name.trim()) ||
                upload.isPending ||
                !!(choices.length && !selection)
              }
              className="justify-self-start"
            >
              {upload.isPending
                ? "Processing…"
                : inspect
                  ? sheet
                    ? "List sheets"
                    : "List tables"
                  : existing
                    ? "Save new version"
                    : "Import dataset"}
              <ArrowRight />
            </Button>
          </fieldset>
        </form>
      </Card>
    </div>
  );
}
export function Library() {
  const { base, list, complete } = useHub();
  const add = useMutation({
    /** @param {string} sample */
    mutationFn: (sample) => api(base + "/sample", saved, "POST", { sample }),
    onSuccess: complete,
  });
  if (list.error)
    return (
      <ErrorState
        message={list.error.message}
        retry={() => void list.refetch()}
      />
    );
  if (!list.data) return <Skeleton className="h-64" />;
  return (
    <>
      <Heading
        title="Dataset library"
        href={base}
        subtitle="Create a private copy of a sample included with scikit-learn. No download required."
      />
      <Failure error={add.error} />
      <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-4 mt-4">
        {Object.entries(list.data.samples).map(([key, title]) => (
          <Card className="grid gap-4" key={key}>
            <Database className="text-violet-500" />
            <h2 className="font-semibold text-lg">{title}</h2>
            <Button
              variant="outline"
              className="justify-self-start"
              disabled={add.isPending}
              aria-label={"Import " + title}
              onClick={() => add.mutate(key)}
            >
              {add.isPending && key === add.variables ? (
                <>
                  <LoaderCircle className="animate-spin" />
                  Importing…
                </>
              ) : (
                <>
                  Add to project
                  <ArrowRight />
                </>
              )}
            </Button>
          </Card>
        ))}
      </div>
    </>
  );
}
/** @type {Array<[string,string,number,number,number]>} */
const fields = [
  ["rows", "Rows", 10, 100000, 1000],
  ["features", "Features", 1, 100, 8],
  ["classes", "Classes", 2, 20, 2],
  ["imbalance", "Class imbalance (%)", 0, 95, 0],
  ["missing", "Missing values (%)", 0, 90, 0],
  ["duplicates", "Duplicate rows (%)", 0, 50, 0],
  ["outliers", "Outlier rows (%)", 0, 50, 0],
  ["noise", "Noise level", 0, 100, 1],
  ["seed", "Random seed", 0, 4294967295, 42],
];
export function Generator() {
  const { base, complete } = useScope();
  const [task, setTask] = useState("classification");
  const classification = task === "classification";
  const generate = useMutation({
    /** @param {Record<string,FormDataEntryValue|number>} data */
    mutationFn: (data) => api(base + "/generate", saved, "POST", data),
    onSuccess: complete,
  });
  function submit(e) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    generate.mutate(
      Object.fromEntries(
        [...data].map(([key, value]) => [
          key,
          key === "name" || key === "task" ? value : Number(value),
        ]),
      ),
    );
  }
  return (
    <div className="max-w-3xl">
      <Heading
        title="Synthetic data generator"
        href={base}
        subtitle="Choose the structure and quality of your data. Repeat the same settings and seed to reproduce it."
      />
      <Card>
        <form onSubmit={submit} className="grid gap-6">
          <Field
            label="Dataset name"
            name="name"
            defaultValue="Synthetic dataset"
            required
            maxLength={100}
          />
          <label className="grid gap-2 text-sm font-medium">
            Task
            <select
              name="task"
              value={task}
              onChange={(e) => setTask(e.target.value)}
              className={control}
            >
              <option value="classification">Classification</option>
              <option value="regression">Regression</option>
            </select>
          </label>
          <div className="grid sm:grid-cols-2 gap-5">
            {fields
              .filter(
                ([key]) =>
                  classification || !["classes", "imbalance"].includes(key),
              )
              .map(([key, label, min, max, initial]) => (
                <Field
                  key={key}
                  name={key}
                  type="number"
                  required
                  min={min}
                  max={max}
                  step={
                    ["rows", "features", "classes", "seed"].includes(key)
                      ? 1
                      : 0.1
                  }
                  label={label}
                  defaultValue={initial}
                />
              ))}
          </div>
          <p className="text-sm text-subtle leading-6">
            Up to 5 million cells including the target.{" "}
            {classification
              ? "Imbalance shifts the distribution toward the first class. Noise is the percentage of labels randomly reassigned."
              : "Noise is the standard deviation of target noise."}{" "}
            Missing values affect features only.
          </p>
          <Failure error={generate.error} />
          <Button className="justify-self-start" disabled={generate.isPending}>
            {generate.isPending ? "Generating…" : "Generate dataset"}{" "}
            <ArrowRight />
          </Button>
        </form>
      </Card>
    </div>
  );
}
