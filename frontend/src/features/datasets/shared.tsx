"use client";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { z } from "zod";
import { api } from "@/lib/api/client";
import { useIdentity } from "@/features/auth/session";
import { notify } from "@/components/feedback";

const version = z.object({
  id: z.uuid(),
  number: z.number(),
  source: z.string(),
  filename: z.string().nullable(),
  row_count: z.number(),
  column_count: z.number(),
  parquet_bytes: z.number(),
  original_bytes: z.number().nullable(),
  sha256: z.string(),
  created_at: z.string(),
  options: z.record(z.string(), z.unknown()),
});
const index = z.object({
  project: z.string(),
  limit_mb: z.number(),
  samples: z.record(z.string(), z.string()),
  items: z.array(z.object({ id: z.uuid(), name: z.string(), latest: version })),
});
export const detail = z.object({
  id: z.uuid(),
  name: z.string(),
  selected: version,
  versions: z.array(version),
  columns: z.array(
    z.object({ name: z.string(), dtype: z.string(), null_count: z.number() }),
  ),
});
export const saved = z.object({
  id: z.uuid(),
  version_id: z.uuid(),
  number: z.number(),
});
export type Detail = z.infer<typeof detail>;
export function useScope() {
  const { projectId, datasetId } = useParams<{
    projectId: string;
    datasetId?: string;
  }>();
  const user = useIdentity().data;
  const router = useRouter();
  const cache = useQueryClient();
  const base = "/projects/" + encodeURIComponent(projectId) + "/datasets";
  const key = ["private", user?.id, "datasets", projectId];
  const path = base + "/" + encodeURIComponent(datasetId ?? "");
  function complete(result: z.infer<typeof saved>) {
    void cache.invalidateQueries({ queryKey: key });
    notify.success("Dataset saved · Version " + result.number);
    router.push(base + "/" + result.id + "/preview");
  }
  return { base, key, path, complete, cache, router };
}
export function useHub() {
  const scope = useScope();
  const list = useQuery({
    queryKey: scope.key,
    queryFn: () => api(scope.base, index),
  });
  return { ...scope, list };
}
export function Heading({
  title,
  subtitle,
  href,
  back = "Dataset Hub",
}: {
  title: string;
  subtitle: string;
  href: string;
  back?: string;
}) {
  return (
    <div className="mb-7">
      <Link
        href={href}
        className="inline-flex gap-2 text-accent items-center text-sm font-medium mb-5"
      >
        <ArrowLeft size={16} />
        {back}
      </Link>
      <h1 className="text-3xl md:text-4xl font-bold tracking-[-.045em] wrap-anywhere">
        {title}
      </h1>
      <p className="mt-2 text-sm text-subtle wrap-anywhere">{subtitle}</p>
    </div>
  );
}
export function bytes(n: number) {
  return n < 1024
    ? n + " B"
    : n < 1048576
      ? (n / 1024).toFixed(1) + " KiB"
      : (n / 1048576).toFixed(1) + " MiB";
}
export const control =
  "rounded-lg border bg-background text-sm font-normal px-3 h-10 min-w-0 max-w-full";
export function Failure({ error }: { error: Error | null }) {
  return error ? (
    <p role="alert" className="text-sm text-danger wrap-anywhere">
      {error.message}
    </p>
  ) : null;
}

export function countLabel(value: number, unit: "row" | "column") {
  return value.toLocaleString() + " " + unit + (value === 1 ? "" : "s");
}
export function dimensions(version: Detail["selected"]) {
  return (
    countLabel(version.row_count, "row") +
    " · " +
    countLabel(version.column_count, "column")
  );
}
