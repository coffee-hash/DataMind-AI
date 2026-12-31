import Link from "next/link";
import { useEffect } from "react";
import { z } from "zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity } from "lucide-react";
import { api } from "@/lib/api/client";
import { Button } from "@/components/ui/button";
import { Card, Table, EmptyState } from "@/components/ui/primitives";
import { control, Failure } from "@/features/datasets/shared";

import { Epochs } from "./epochs";
import { job } from "./job";
const catalog = z.record(z.string(), z.array(z.string()));
export const history = z.object({
  algorithms: catalog,
  metrics: catalog,
  recipes: z.array(z.object({ id: z.uuid(), name: z.string() })),
  jobs: z.array(job),
});
export type History = z.infer<typeof history>;
export const active = (state?: string) =>
  ["queued", "running", "cancelling"].includes(state ?? "");

export function useTraining(
  url: string,
  userKey: readonly unknown[],
  select: (id: string) => void,
) {
  const cache = useQueryClient();
  const queryKey = [...userKey, url];
  const query = useQuery({
    queryKey,
    queryFn: () => api(url, history),
    refetchInterval: (q) =>
      active(q.state.data?.jobs[0]?.state) ? 3000 : false,
  });
  const start = useMutation({
    mutationFn: ({ plan, source }: { plan: object; source?: string }) =>
      api(source ? url + "/" + source + "/evaluate" : url, job, "POST", plan),
    onSuccess: (data) => {
      select(data.id);
      cache.setQueryData<History>(
        queryKey,
        (h) =>
          h && {
            ...h,
            jobs: [data, ...h.jobs.filter((j) => j.id !== data.id)],
          },
      );
    },
  });
  const latest = query.data?.jobs[0];
  const stream = active(latest?.state)
    ? url + "/" + latest?.id + "/events"
    : null;
  const key = JSON.stringify(queryKey);
  useEffect(() => {
    if (!stream) return;
    const ws = new WebSocket(
      (location.protocol === "https:" ? "wss://" : "ws://") +
        location.host +
        "/api/v1" +
        stream,
    );
    ws.onmessage = (e) => {
      const data = job.parse(JSON.parse(e.data));
      cache.setQueryData<History>(
        JSON.parse(key),
        (h) =>
          h && { ...h, jobs: h.jobs.map((j) => (j.id === data.id ? data : j)) },
      );
    };
    return () => ws.close();
  }, [stream, key, cache]);
  const cancel = useMutation({
    mutationFn: (id: string) => api(url + "/" + id + "/cancel", job, "POST"),
    onSuccess: () => cache.invalidateQueries({ queryKey }),
  });
  return { query, start, cancel };
}

export function Runs({
  evaluatePath,
  jobs,
  id,
  select,
  cancel,
}: {
  evaluatePath: string;
  jobs: History["jobs"];
  id: string;
  select: (id: string) => void;
  cancel: ReturnType<typeof useTraining>["cancel"];
}) {
  const item = jobs.find((j) => j.id === id) ?? jobs[0];
  return (
    <div className="min-w-0 space-y-5">
      <Card className="space-y-4">
        <h2 className="font-semibold">07 · Training progress</h2>
        {!item ? (
          <EmptyState
            icon={<Activity className="text-accent" />}
            title="No runs yet"
          >
            Choose your candidates and start a comparison.
          </EmptyState>
        ) : (
          <>
            <select
              className={control + " w-full"}
              aria-label="Training history"
              value={item.id}
              onChange={(e) => select(e.target.value)}
            >
              {jobs.map((j) => (
                <option value={j.id} key={j.id}>
                  {new Date(j.created).toLocaleString()} · {j.config.task} ·{" "}
                  {j.config.network
                    ? j.config.network.architecture + " · "
                    : j.config.source_job
                      ? "Evaluation · "
                      : ""}{" "}
                  {j.state}
                </option>
              ))}
            </select>
            <div className="flex justify-between text-sm">
              <span className="capitalize">{item.state}</span>
              <span>
                {item.duration.toFixed(1)} s · {item.progress}%
              </span>
            </div>
            <progress
              aria-label="Training progress"
              className="w-full accent-blue-600 h-2"
              max={100}
              value={item.progress}
            />
            <p className="text-sm" role="status">
              {item.stage}
            </p>
            {active(item.state) && (
              <Button
                variant="outline"
                disabled={cancel.isPending || item.state === "cancelling"}
                onClick={() => cancel.mutate(item.id)}
              >
                Cancel training
              </Button>
            )}
            <Failure error={cancel.error} />
            {item.state === "completed" && (
              <Button asChild>
                <Link href={evaluatePath + "&job=" + item.id}>
                  {item.config.network
                    ? "View leaderboard"
                    : "Evaluate & optimize"}
                </Link>
              </Button>
            )}
            <details className="text-xs text-subtle">
              <summary>Recorded configuration</summary>
              <pre className="mt-3 overflow-auto">
                {JSON.stringify(item.config, null, 2)}
              </pre>
            </details>
          </>
        )}
      </Card>
      {item?.epochs?.length && item.config.network ? (
        <Epochs rows={item.epochs} max={item.config.network.epochs} />
      ) : null}
      <Card className="space-y-4">
        <h2 className="font-semibold">08 · Model comparison</h2>
        {item && (
          <p className="text-sm text-subtle">
            {item.config.target ?? "Clusters"} · {item.config.metric} ·{" "}
            {item.config.folds} folds ·{" "}
            {["MAE", "RMSE"].includes(item.config.metric) ? "Lower" : "Higher"}{" "}
            is better
          </p>
        )}
        {item?.results.length ? (
          <Table>
            <thead>
              <tr>
                <th>Model</th>
                <th>CV</th>
                <th>Test</th>
                <th>Time</th>
              </tr>
            </thead>
            <tbody>
              {item.results.map((r) => (
                <tr
                  key={r.id}
                  className={
                    r.test !== undefined
                      ? "bg-blue-500/10 text-accent font-semibold"
                      : ""
                  }
                >
                  <td>{r.algorithm}</td>
                  {r.error ? (
                    <td colSpan={2} className="text-danger">
                      {r.error}
                    </td>
                  ) : (
                    <>
                      <td>{r.validation?.toFixed(4)}</td>
                      <td>{r.test?.toFixed(4) ?? "—"}</td>
                    </>
                  )}
                  <td>{r.duration.toFixed(2)}s</td>
                </tr>
              ))}
            </tbody>
          </Table>
        ) : null}
        <p className="text-sm text-subtle">
          {item?.config.network || item?.config.source_job
            ? "Evaluation runs compare validation folds only. Open the leaderboard to select a model."
            : "Only the best mean validation score advances to the reserved test partition. Repeated runs can bias your estimate."}
        </p>
      </Card>
    </div>
  );
}
