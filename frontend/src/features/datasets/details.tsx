"use client";
import { useState, type FormEvent } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { useQuery, useMutation } from "@tanstack/react-query";
import { z } from "zod";
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  Download,
  Trash2,
  ChevronLeft,
  ChevronRight,
  Table2,
  List,
  FileClock,
  ChartNoAxesCombined,
  SlidersHorizontal,
  ChartColumn,
} from "lucide-react";
import { Card, Skeleton, Table } from "@/components/ui/primitives";
import { Button } from "@/components/ui/button";
import { Modal } from "@/components/ui/modal";
import { Field } from "@/components/ui/form";
import { ErrorState, notify } from "@/components/feedback";
import { api, downloadFile } from "@/lib/api/client";
import {
  bytes,
  dimensions,
  countLabel,
  control,
  detail,
  type Detail,
  Heading,
  Failure,
  useScope,
} from "./shared";

function Metadata({ data }: { data: Detail }) {
  const { path, key, base, router, cache } = useScope();
  const [open, setOpen] = useState(false);
  const rename = useMutation({
    mutationFn: (name: FormDataEntryValue | null) =>
      api(path, z.object({ name: z.string() }), "PATCH", { name }),
    onSuccess: () => {
      void cache.invalidateQueries({ queryKey: key });
      notify.success("Dataset renamed");
    },
  });
  const remove = useMutation({
    mutationFn: () => api(path, z.null(), "DELETE"),
    onSuccess: () => {
      setOpen(false);
      void cache.invalidateQueries({ queryKey: key, exact: true });
      router.replace(base);
      notify.success("Dataset deleted");
    },
  });
  const v = data.selected;
  return (
    <div className="grid gap-5 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
      <Card className="min-w-0">
        <h2 className="font-semibold text-lg mb-4">Column schema</h2>
        <div className="overflow-auto max-h-[560px]">
          <Table>
            <thead>
              <tr>
                <th>Column</th>
                <th>Detected type</th>
                <th>Missing</th>
              </tr>
            </thead>
            <tbody>
              {data.columns.map((c) => (
                <tr key={c.name}>
                  <td className="wrap-anywhere">{c.name}</td>
                  <td className="text-accent">{c.dtype}</td>
                  <td>{c.null_count.toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </Table>
        </div>
      </Card>
      <div className="grid gap-5 content-start min-w-0">
        <Card>
          <h2 className="font-semibold text-lg flex gap-2 items-center">
            <FileClock size={20} />
            Version details
          </h2>
          <dl className="grid gap-3 mt-5 text-sm">
            {Object.entries({
              Source: v.source,
              Imported: new Date(v.created_at).toLocaleString(),
              ...(v.filename
                ? {
                    "Original file": v.filename,
                    "File size": bytes(v.original_bytes!),
                  }
                : {}),
              ...v.options,
              "Parquet SHA-256": v.sha256,
            }).map(([k, val]) => (
              <div className="flex justify-between items-start gap-4" key={k}>
                <dt className="text-subtle shrink-0">{k}</dt>
                <dd className="text-right wrap-anywhere">
                  {val === "\t" ? "Tab" : String(val)}
                </dd>
              </div>
            ))}
          </dl>
          <Button className="mt-5 w-full" variant="outline" asChild>
            <Link href={base + "/upload?dataset=" + data.id}>
              Upload new version
            </Link>
          </Button>
        </Card>
        <Card>
          <form
            className="grid gap-4"
            onSubmit={(e) => {
              e.preventDefault();
              rename.mutate(new FormData(e.currentTarget).get("name"));
            }}
          >
            <Field
              label="Dataset name"
              name="name"
              defaultValue={data.name}
              required
              maxLength={100}
              pattern=".*\S.*"
            />
            <Failure error={rename.error} />
            <Button disabled={rename.isPending} variant="outline">
              Rename dataset
            </Button>
          </form>
          <Modal
            open={open}
            onOpenChange={setOpen}
            title="Delete dataset?"
            description="All versions, original files and normalized copies will be permanently deleted."
            trigger={
              <Button className="text-danger w-full mt-3" variant="ghost">
                <Trash2 />
                Delete dataset
              </Button>
            }
          >
            <p className="font-semibold mb-5 wrap-anywhere">{data.name}</p>
            <Failure error={remove.error} />
            <div className="flex gap-2">
              <Button
                className="bg-red-700"
                disabled={remove.isPending}
                onClick={() => remove.mutate()}
              >
                Confirm deletion
              </Button>
              <Button variant="outline" onClick={() => setOpen(false)}>
                Cancel
              </Button>
            </div>
          </Modal>
        </Card>
      </div>
    </div>
  );
}

const rows = z.object({
  total: z.number(),
  rows: z.array(z.array(z.string().nullable())),
});
function Grid({ data, url }: { data: Detail; url: string }) {
  const { key } = useScope();
  const [offset, move] = useState(0);
  const [limit, size] = useState(25);
  const [column, filter] = useState("");
  const [op, operator] = useState("contains");
  const [params, apply] = useState("");
  const [sort, order] = useState({ index: -1, desc: false });
  const query = new URLSearchParams(params);
  query.set("offset", String(offset));
  query.set("limit", String(limit));
  if (sort.index >= 0) {
    query.set("sort", String(sort.index));
    query.set("descending", String(sort.desc));
  }
  const result = useQuery({
    queryKey: [...key, url, query.toString()],
    queryFn: ({ signal }) =>
      api(url + "/rows?" + query, rows, "GET", undefined, signal),
  });
  function search(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const next = new URLSearchParams();
    for (const [k, v] of form) if (v) next.set(k, String(v));
    apply(next.toString());
    move(0);
  }
  const total = result.data?.total ?? 0;
  return (
    <Card className="p-0 overflow-hidden min-w-0">
      <form
        onSubmit={search}
        onReset={() => {
          apply("");
          move(0);
          filter("");
          operator("contains");
          order({ index: -1, desc: false });
        }}
        className="p-4 flex flex-wrap gap-2"
      >
        <input
          className={control + " flex-1 min-w-36"}
          name="search"
          type="search"
          placeholder="Search all columns"
          aria-label="Search all columns"
          maxLength={200}
        />
        <select
          className={control + " max-w-48"}
          name="column"
          aria-label="Filter column"
          value={column}
          onChange={(e) => filter(e.target.value)}
        >
          <option value="">Filter column</option>
          {data.columns.map((c, i) => (
            <option key={i} value={i}>
              {c.name}
            </option>
          ))}
        </select>
        {column !== "" && (
          <>
            <select
              name="op"
              aria-label="Filter operation"
              className={control}
              value={op}
              onChange={(e) => operator(e.target.value)}
            >
              <option value="contains">Contains</option>
              <option value="equals">Equals</option>
              <option value="gt">Greater than</option>
              <option value="lt">Less than</option>
              <option value="missing">Is missing</option>
            </select>
            {op !== "missing" && (
              <input
                required
                name="value"
                className={control + " w-36"}
                maxLength={200}
                aria-label="Filter value"
                placeholder="Filter value"
              />
            )}
          </>
        )}
        <Button>Apply</Button>
        <Button variant="ghost" type="reset">
          Clear
        </Button>
      </form>
      {result.error ? (
        <div className="p-5">
          <ErrorState
            message={result.error.message}
            retry={() => void result.refetch()}
          />
        </div>
      ) : result.isPending ? (
        <Skeleton className="h-60" />
      ) : (
        <>
          <div className="overflow-auto max-h-[55vh]">
            <table className="min-w-full text-sm text-left whitespace-nowrap">
              <thead className="sticky top-0 bg-muted">
                {/* Only positional indices are sent for sorting. */}
                <tr>
                  {data.columns.map((c, i) => {
                    const active = sort.index === i;
                    const Icon = active
                      ? sort.desc
                        ? ArrowDown
                        : ArrowUp
                      : ArrowUpDown;
                    return (
                      <th
                        key={i}
                        aria-sort={
                          active
                            ? sort.desc
                              ? "descending"
                              : "ascending"
                            : "none"
                        }
                        className="border-y"
                      >
                        <button
                          className="px-4 py-3 text-left cursor-pointer w-full"
                          onClick={() => {
                            order({ index: i, desc: active && !sort.desc });
                            move(0);
                          }}
                        >
                          <span className="flex items-center gap-2">
                            {c.name}
                            <Icon size={15} />
                          </span>
                          <span className="text-xs font-normal text-subtle">
                            {c.dtype}
                          </span>
                        </button>
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody>
                {result.data.rows.map((row, i) => (
                  <tr key={i} className="border-b hover:bg-muted/50">
                    {row.map((cell, j) => (
                      <td
                        key={j}
                        className="px-4 py-3 max-w-80 truncate"
                        title={cell ?? "Missing"}
                      >
                        {cell ?? (
                          <span className="text-subtle italic">null</span>
                        )}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!total && (
            <p className="py-10 text-center text-sm text-subtle">
              No rows match these filters.
            </p>
          )}
          <div className="flex flex-wrap items-center gap-3 p-4 text-sm">
            <p className="mr-auto text-subtle" aria-live="polite">
              {total ? offset + 1 : 0}–{Math.min(total, offset + limit)} of{" "}
              {countLabel(total, "row")}
            </p>
            <select
              aria-label="Rows per page"
              className={control}
              value={limit}
              onChange={(e) => {
                size(Number(e.target.value));
                move(0);
              }}
            >
              {[10, 25, 50, 100].map((n) => (
                <option value={n} key={n}>
                  {n} per page
                </option>
              ))}
            </select>
            <Button
              variant="outline"
              size="icon"
              disabled={!offset}
              aria-label="Previous page"
              onClick={() => move(offset - limit)}
            >
              <ChevronLeft />
            </Button>
            <Button
              variant="outline"
              size="icon"
              disabled={offset + limit >= total}
              aria-label="Next page"
              onClick={() => move(offset + limit)}
            >
              <ChevronRight />
            </Button>
          </div>
        </>
      )}
    </Card>
  );
}

function Dataset({ preview }: { preview: boolean }) {
  const { base, path, key } = useScope();
  const selection = encodeURIComponent(useSearchParams().get("version") ?? "");
  const info = useQuery({
    queryKey: [...key, path, selection],
    queryFn: () =>
      api(path + (selection ? "?version=" + selection : ""), detail),
  });
  const download = useMutation({
    mutationFn: ({ url, name }: { url: string; name: string }) =>
      downloadFile(url, name),
    onError: (e) => notify.error(e.message),
  });
  if (info.error)
    return (
      <ErrorState
        message={info.error.message}
        retry={() => void info.refetch()}
      />
    );
  if (!info.data) return <Skeleton className="h-64" />;
  const data = info.data,
    v = data.selected,
    url = path + "/versions/" + v.id;
  return (
    <>
      <Heading
        title={data.name}
        href={base}
        subtitle={dimensions(v) + " · " + bytes(v.parquet_bytes) + " Parquet"}
      />
      <div className="flex flex-wrap items-center gap-3 mb-6">
        <select
          aria-label="Version history"
          className={control + " mr-auto"}
          value={v.id}
          onChange={(e) =>
            window.history.replaceState(null, "", "?version=" + e.target.value)
          }
        >
          {data.versions.map((item) => (
            <option key={item.id} value={item.id}>
              Version {item.number} · {item.source} ·{" "}
              {new Date(item.created_at).toLocaleDateString()}
            </option>
          ))}
        </select>
        <Button
          variant="outline"
          disabled={download.isPending}
          onClick={() =>
            download.mutate({
              url: url + "/download",
              name: "dataset-v" + v.number + ".parquet",
            })
          }
        >
          <Download />
          Parquet
        </Button>
        {v.filename && (
          <Button
            variant="outline"
            disabled={download.isPending}
            onClick={() =>
              download.mutate({
                url: url + "/download?format=original",
                name: v.filename!,
              })
            }
          >
            <Download />
            Original
          </Button>
        )}
        <Button variant="outline" asChild>
          <Link href={path + "/explore?version=" + v.id}>
            <ChartColumn />
            Explore
          </Link>
        </Button>
        <Button variant="outline" asChild>
          <Link href={path + "/assistant?version=" + v.id}>AI assistant</Link>
        </Button>
        <Button variant="outline" asChild>
          <Link href={path + "/sql?version=" + v.id}>SQL Playground</Link>
        </Button>
        <Button variant="outline" asChild>
          <Link href={path + "/train?version=" + v.id}>Train</Link>
        </Button>
        <Button variant="outline" asChild>
          <Link href={path + "/clean?version=" + v.id}>
            <SlidersHorizontal />
            Preprocess
          </Link>
        </Button>
        <Button variant="outline" asChild>
          <Link href={path + "/quality?version=" + v.id}>
            <ChartNoAxesCombined />
            Data quality
          </Link>
        </Button>
        <Button asChild>
          <Link
            href={(preview ? path : path + "/preview") + "?version=" + v.id}
          >
            {preview ? (
              <>
                <List />
                Details
              </>
            ) : (
              <>
                <Table2 />
                Preview
              </>
            )}
          </Link>
        </Button>
      </div>
      {preview ? (
        <>
          <Grid data={data} key={v.id} url={url} />
          <p className="text-xs text-subtle mt-4">
            Sort with column headers. Preview values are limited to 512
            characters.
          </p>
        </>
      ) : (
        <Metadata data={data} />
      )}
    </>
  );
}
export function Details() {
  return <Dataset preview={false} />;
}
export function Preview() {
  return <Dataset preview />;
}
