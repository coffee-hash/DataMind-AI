"use client";
import { useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  ArrowUp,
  ArrowDown,
  Bookmark,
  Trash2,
  SlidersHorizontal,
  Sparkles,
  Filter as FilterIcon,
  Plus,
} from "lucide-react";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Card, Skeleton } from "@/components/ui/primitives";
import { ErrorState, notify } from "@/components/feedback";
import {
  useHub,
  useScope,
  detail,
  control,
  Heading,
  type Detail,
} from "@/features/datasets/shared";
import { api } from "@/lib/api/client";
import { board, type Filter, type Chart, fmt } from "./schema";
import { Builder, Filters } from "./controls";
import { ChartCard } from "./chart";
import { Statistics, Hypotheses } from "./statistics";

const sections = [
  "Automatic EDA",
  "Chart builder",
  "Saved dashboard",
  "Statistics",
  "Hypothesis tests",
] as const;
type Section = (typeof sections)[number];
type Edit = { save: Chart } | { remove: string } | { order: string[] };

function Dashboard({ info }: { info: Detail }) {
  const { path, key, cache } = useScope();
  const root = path + "/versions/" + info.selected.id + "/explore";
  const [section, setSection] = useState<Section>("Automatic EDA");
  const [global, setGlobal] = useState<Filter[]>([]);
  const [draft, setDraft] = useState<Filter[]>([]);
  const [chartDraft, setChartDraft] = useState<Chart | null>(null);
  const baseKey = [...key, root];
  const query = useQuery({
    queryKey: [...baseKey, global],
    queryFn: () => api(root, board, "POST", { filters: global }),
    staleTime: 60000,
    retry: false,
    refetchOnWindowFocus: false,
  });
  const write = useMutation({
    mutationFn: async (edit: Edit) => {
      if ("save" in edit)
        await api(
          root + "/charts",
          z.object({ id: z.uuid() }),
          "POST",
          edit.save,
        );
      else if ("remove" in edit)
        await api(root + "/charts/" + edit.remove, z.null(), "DELETE");
      else
        await api(
          root + "/order",
          z.object({ ids: z.array(z.uuid()) }),
          "PATCH",
          { ids: edit.order },
        );
    },
    onSuccess: async (_, edit) => {
      if ("save" in edit) {
        notify.success("Chart saved");
        setSection("Saved dashboard");
      }
      if ("remove" in edit) notify.success("Chart deleted");
      await cache.invalidateQueries({ queryKey: baseKey });
    },
    onError: (e) => {
      notify.error(e.message);
      void query.refetch();
    },
  });
  function save(c: Chart) {
    write.mutate({ save: c });
  }
  const data = query.data;
  const saved = data?.saved ?? [];
  function move(index: number, delta: number) {
    const order = saved.map((c) => c.id!);
    order.splice(index + delta, 0, ...order.splice(index, 1));
    write.mutate({ order });
  }
  function builder(c: Chart | null) {
    setChartDraft(c);
    setSection("Chart builder");
  }
  return (
    <div className="space-y-5">
      <div className="flex justify-between flex-wrap items-center gap-3">
        <div className="flex flex-wrap items-center gap-3 text-sm text-subtle">
          <strong className="text-foreground">
            {data ? fmt(data.rows) : "…"} of {fmt(info.selected.row_count)} rows
          </strong>
          <span>{info.columns.length} columns</span>
          <span>{saved.length} saved</span>
        </div>
        <Button onClick={() => builder(null)}>
          <Plus />
          New chart
        </Button>
      </div>
      <details className="rounded-xl bg-card border px-4 py-3 text-sm">
        <summary className="cursor-pointer font-medium">
          <FilterIcon size={16} className="inline mr-2 text-accent" />
          Global filters · {global.length} active
        </summary>
        <p className="text-xs mt-3 mb-2 text-subtle">
          All conditions must match. Global filters affect this view, including
          tests. Use chart filters to save a condition.
        </p>
        <Filters
          names={info.columns.map((c) => c.name)}
          value={draft}
          change={setDraft}
        >
          <Button disabled={query.isFetching} onClick={() => setGlobal(draft)}>
            Apply filters
          </Button>
          <Button
            variant="ghost"
            onClick={() => {
              setDraft([]);
              setGlobal([]);
            }}
          >
            Reset filters
          </Button>
        </Filters>
      </details>
      <nav
        aria-label="Analysis views"
        className="flex gap-2 flex-wrap border-b"
      >
        {sections.map((label) => (
          <button
            key={label}
            className={
              "cursor-pointer text-sm font-medium px-2 py-3 border-b-2 " +
              (label === section
                ? "text-accent border-accent"
                : "border-transparent text-subtle hover:text-accent")
            }
            aria-pressed={label === section}
            onClick={() => setSection(label)}
          >
            {label}
          </button>
        ))}
      </nav>
      {query.isFetching && (
        <p role="status" className="text-sm text-subtle">
          Computing filtered results…
        </p>
      )}
      {query.error ? (
        <ErrorState
          message={query.error.message}
          retry={() => void query.refetch()}
        />
      ) : !data ? (
        <div className="grid md:grid-cols-2 gap-4">
          <Skeleton className="h-72" />
          <Skeleton className="h-72" />
        </div>
      ) : (
        <>
          {!data.rows && (
            <Card>
              No rows match. Adjust the global filters to see results.
            </Card>
          )}
          {section === "Automatic EDA" && (
            <>
              {data.insights.length > 0 && (
                <Card className="bg-accent/5 border-accent/15 p-5">
                  <h2 className="font-semibold flex gap-2 items-center">
                    <Sparkles size={18} className="text-accent" />
                    Highlights
                  </h2>
                  <ul className="mt-3 grid md:grid-cols-3 gap-4 text-sm leading-6">
                    {data.insights.map((v, i) => (
                      <li key={i} className="wrap-anywhere">
                        {v}
                      </li>
                    ))}
                  </ul>
                </Card>
              )}
              <div className="grid lg:grid-cols-2 gap-5 items-start">
                {data.automatic.map((plot, i) => (
                  <ChartCard key={i} plot={plot}>
                    <Button
                      size="icon"
                      variant="ghost"
                      aria-label={"Customize " + plot.config.title}
                      title="Customize"
                      onClick={() => builder(plot.config)}
                    >
                      <SlidersHorizontal />
                    </Button>
                    <Button
                      size="icon"
                      variant="outline"
                      disabled={write.isPending}
                      aria-label={"Save " + plot.config.title}
                      title="Save chart"
                      onClick={() => save(plot.config)}
                    >
                      <Bookmark />
                    </Button>
                  </ChartCard>
                ))}
              </div>
            </>
          )}
          {section === "Chart builder" && (
            <Builder
              key={JSON.stringify(global)}
              root={root}
              draft={chartDraft}
              setDraft={setChartDraft}
              stats={data.stats}
              global={global}
              busy={write.isPending}
              save={save}
            />
          )}
          {section === "Statistics" && <Statistics stats={data.stats} />}
          {section === "Hypothesis tests" && (
            <Hypotheses
              key={JSON.stringify(global)}
              root={root}
              global={global}
              stats={data.stats}
            />
          )}
          {section === "Saved dashboard" &&
            (!saved.length ? (
              <Card className="text-sm text-subtle">
                Save an automatic chart or build your own to start this
                dashboard.
              </Card>
            ) : (
              <div className="grid lg:grid-cols-2 gap-5 items-start">
                {saved.map((plot, i) => (
                  <ChartCard key={plot.id} plot={plot}>
                    <Button
                      size="icon"
                      variant="ghost"
                      aria-label={"Customize card " + (i + 1)}
                      onClick={() => builder(plot.config)}
                    >
                      <SlidersHorizontal />
                    </Button>
                    {[-1, 1].map((delta) => (
                      <Button
                        key={delta}
                        variant="ghost"
                        size="icon"
                        disabled={write.isPending || !saved[i + delta]}
                        aria-label={
                          "Move card " + (i + 1) + (delta < 0 ? " up" : " down")
                        }
                        onClick={() => move(i, delta)}
                      >
                        {delta < 0 ? <ArrowUp /> : <ArrowDown />}
                      </Button>
                    ))}
                    <Button
                      variant="ghost"
                      size="icon"
                      disabled={write.isPending}
                      aria-label={"Delete card " + (i + 1)}
                      onClick={() => {
                        if (window.confirm("Delete this saved visualization?"))
                          write.mutate({ remove: plot.id! });
                      }}
                    >
                      <Trash2 />
                    </Button>
                  </ChartCard>
                ))}
              </div>
            ))}
        </>
      )}
    </div>
  );
}

export function Studio() {
  const { base, path, key, list, router } = useHub();
  const version = encodeURIComponent(useSearchParams().get("version") ?? "");
  const info = useQuery({
    queryKey: [...key, path, version],
    queryFn: () => api(path + (version ? "?version=" + version : ""), detail),
  });
  const error = info.error ?? list.error;
  if (error)
    return (
      <ErrorState
        message={error.message}
        retry={() => {
          void info.refetch();
          void list.refetch();
        }}
      />
    );
  if (!info.data || !list.data) return <Skeleton className="h-60" />;
  const data = info.data;
  return (
    <>
      <div className="flex items-end flex-wrap justify-between gap-x-5">
        <div className="min-w-0">
          <Heading
            title="Exploration studio"
            href={base}
            subtitle={list.data.project + " · " + data.name}
          />
        </div>
        <div className="flex flex-wrap items-center mb-7 gap-2 min-w-0">
          <select
            aria-label="Dataset"
            className={control + " w-48"}
            value={data.id}
            onChange={(e) =>
              router.push(base + "/" + e.target.value + "/explore")
            }
          >
            {list.data.items.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
          <select
            aria-label="Version"
            className={control}
            value={data.selected.id}
            onChange={(e) =>
              window.history.replaceState(
                null,
                "",
                "?version=" + e.target.value,
              )
            }
          >
            {data.versions.map((v) => (
              <option key={v.id} value={v.id}>
                Version {v.number}
              </option>
            ))}
          </select>
        </div>
      </div>
      <Dashboard key={data.selected.id} info={data} />
    </>
  );
}
