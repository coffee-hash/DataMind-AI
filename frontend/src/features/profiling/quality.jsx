"use client";
import Link from "next/link";
import { useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  CircleDashed,
  Copy,
  Database,
  Info,
  SlidersHorizontal,
} from "lucide-react";
import { Card, Skeleton } from "@/components/ui/primitives";
import { ErrorState, notify } from "@/components/feedback";
import { api } from "@/lib/api/client";
import {
  Heading,
  bytes,
  control,
  detail,
  useScope,
} from "@/features/datasets/shared";
import { result, fmt, pct } from "./report";
import { Columns, Distribution, Missing, Outliers } from "./columns";
import { Breakdown, Recommendations } from "./checks";
function Overview({ data: d }) {
  const sampled = d.sample_size < d.rows;
  return (
    <>
      {sampled && (
        <div className="flex gap-3 bg-accent/10 p-4 rounded-xl text-sm">
          <Info className="shrink-0 text-accent" size={18} />
          <p>
            <strong>Sampled analysis</strong> · Correlations and text type
            inference use {fmt(d.sample_size)} of {fmt(d.rows)} rows (seed{" "}
            {d.seed}). These estimates can affect the score. Counts,
            distributions and other statistics use all rows.
          </p>
        </div>
      )}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Card className="flex gap-4 items-center p-5">
          <div
            className="size-20 rounded-full flex items-center justify-center shrink-0"
            style={{
              background:
                "conic-gradient(var(--accent) " +
                d.score +
                "%, var(--muted) 0)",
            }}
          >
            <div
              className="size-[68px] rounded-full flex items-center justify-center bg-card font-bold text-lg tracking-tight"
              role="meter"
              aria-label="Quality score"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={d.score}
            >
              {d.score}
            </div>
          </div>
          <div>
            <h2 className="font-semibold text-sm">Quality score</h2>
            <a href="#score" className="inline-block text-xs mt-1 text-accent">
              View deductions
            </a>
          </div>
        </Card>
        {[
          {
            title: "Dataset dimensions",
            value: fmt(d.rows) + " × " + fmt(d.width),
            hint: "Rows × columns · " + bytes(d.memory) + " in memory",
            Icon: Database,
          },
          {
            title: "Missing values",
            value: pct(d.missing_percent),
            hint: fmt(d.missing) + " null cells",
            Icon: CircleDashed,
          },
          {
            title: "Duplicate rows",
            value: pct(d.duplicate_percent),
            hint: fmt(d.duplicates) + " repeats after first occurrence",
            Icon: Copy,
          },
        ].map(({ title, value, hint, Icon }) => (
          <Card key={title} className="p-5">
            <h2 className="text-sm font-medium flex justify-between text-subtle">
              {title}
              <Icon size={17} />
            </h2>
            <p className="text-2xl font-semibold tracking-tight my-1">
              {value}
            </p>
            <p className="text-xs text-subtle">{hint}</p>
          </Card>
        ))}
      </div>
      <div className="flex flex-wrap gap-5 text-sm text-subtle">
        {[
          ["Numeric", d.types.numeric, "bg-accent"],
          ["Categorical", d.types.categorical, "bg-teal-500"],
          ["Date & time", d.types.datetime, "bg-violet-500"],
        ].map(([label, value, color]) => (
          <span key={label} className="flex items-center gap-2">
            <span className={"size-2 rounded-full " + color} />
            {label} {value}
          </span>
        ))}
        <a href="#columns" className="text-accent font-medium sm:ml-auto">
          Explore columns ↓
        </a>
      </div>
    </>
  );
}
function Dashboard({ version }) {
  const { key, path, cache } = useScope();
  const url = path + "/versions/" + version + "/profile";
  const queryKey = [...key, url];
  const [selected, setSelected] = useState(0);
  const query = useQuery({
    queryKey,
    queryFn: () => api(url, result, "POST", {}),
    retry: false,
  });
  const save = useMutation({
    /** @param {{target?:number,weights?:object}|undefined} options */
    mutationFn: (options) => api(url, result, "POST", options),
    onSuccess: (saved) => {
      cache.setQueryData(queryKey, saved);
      notify.success("Quality settings saved");
    },
    onError: (e) => notify.error(e.message),
  });
  if (query.error)
    return (
      <ErrorState
        message={query.error.message}
        retry={() => void query.refetch()}
      />
    );
  if (!query.data)
    return (
      <div role="status" className="text-sm text-subtle">
        Profiling this version…
        <Skeleton className="h-48 mt-4" />
      </div>
    );
  const d = query.data.report;
  const target = d.target == null ? null : d.columns[d.target];
  function inspect(index) {
    setSelected(index);
    document
      .getElementById("distribution")
      ?.scrollIntoView({ block: "center" });
    const select = document.querySelector("#distribution select");
    if (select instanceof HTMLSelectElement)
      select.focus({ preventScroll: true });
  }
  return (
    <div className="space-y-5 [&_[id]]:scroll-mt-24">
      <div className="flex flex-wrap gap-3 items-center text-sm">
        <label className="flex items-center gap-3 flex-wrap max-w-full font-medium">
          Classification target
          <select
            className={control + " w-52"}
            disabled={save.isPending}
            value={d.target ?? ""}
            onChange={(e) =>
              save.mutate({
                target: e.target.value === "" ? null : Number(e.target.value),
              })
            }
          >
            <option value="">None selected</option>
            {d.columns.map((c) => (
              <option key={c.index} value={c.index}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
        <a
          className="inline-flex items-center gap-2 text-accent sm:ml-auto"
          href="#score"
        >
          <SlidersHorizontal size={16} />
          Adjust weights
        </a>
      </div>
      {target && (
        <p className="text-sm text-subtle" role="status">
          {d.checks.find((c) => c.key === "imbalance")?.reason ??
            target.distinct +
              " classes · Largest " +
              fmt(target.frequencies[0]?.count) +
              " · Smallest " +
              fmt(target.minority) +
              " · Missing targets excluded"}
        </p>
      )}
      <Overview data={d} />
      <div className="grid gap-5 lg:grid-cols-2 items-start">
        <Recommendations data={d} inspect={inspect} />
        <Distribution selected={selected} data={d} choose={setSelected} />
        <Missing data={d} inspect={inspect} />
        <Outliers data={d} inspect={inspect} />
      </div>
      <Columns data={d} inspect={inspect} />
      <Breakdown data={d} update={save.mutate} pending={save.isPending} />
      <p className="text-xs text-subtle">
        Profile created {new Date(query.data.created_at).toLocaleString()} ·
        This report leaves the source and stored version unchanged.
      </p>
    </div>
  );
}
export function Quality() {
  const { path, key } = useScope();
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
  if (!info.data) return <Skeleton className="h-64" />;
  const v = info.data.selected;
  return (
    <>
      <div className="flex flex-wrap justify-between gap-x-4 items-end">
        <div className="min-w-0">
          <Heading
            href={path + "/preview?version=" + v.id}
            back="Dataset preview"
            title="Data quality"
            subtitle={info.data.name + " · Version " + v.number}
          />
        </div>
        <Link
          className="text-accent font-medium text-sm mb-7 sm:ml-auto sm:mr-3"
          href={path + "/clean?version=" + v.id}
        >
          Preprocess →
        </Link>
        <select
          aria-label="Version history"
          value={v.id}
          className={control + " mb-7"}
          onChange={(e) =>
            window.history.replaceState(null, "", "?version=" + e.target.value)
          }
        >
          {info.data.versions.map((item) => (
            <option value={item.id} key={item.id}>
              Version {item.number} · {item.source}
            </option>
          ))}
        </select>
      </div>
      <Dashboard key={v.id} version={v.id} />
    </>
  );
}
