"use client";
import Link from "next/link";
import { useState } from "react";
import {
  ArrowUpRight,
  FileSpreadsheet,
  BookOpen,
  CloudUpload,
  Dices,
  FolderOpen,
  Search,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, EmptyState, Skeleton } from "@/components/ui/primitives";
import { ErrorState } from "@/components/feedback";
import { dimensions, bytes, control, Heading, useHub } from "./shared";

const actions = [
  {
    Icon: CloudUpload,
    title: "Upload dataset",
    text: "CSV, Excel, JSON, Parquet or SQLite",
    route: "/upload",
    color: "bg-blue-100 text-blue-700",
  },
  {
    Icon: BookOpen,
    title: "Dataset library",
    text: "Explore five built-in datasets",
    route: "/library",
    color: "bg-violet-100 text-violet-700",
  },
  {
    Icon: Dices,
    title: "Generate data",
    text: "Build a synthetic dataset",
    route: "/generate",
    color: "bg-teal-100 text-teal-700",
  },
];
export function Hub() {
  const { base, list } = useHub();
  const [search, setSearch] = useState("");
  if (list.error)
    return (
      <ErrorState
        message={list.error.message}
        retry={() => void list.refetch()}
      />
    );
  if (!list.data) return <Skeleton className="h-64" />;
  const items = list.data.items.filter((d) =>
    d.name.toLowerCase().includes(search.toLowerCase()),
  );
  return (
    <>
      <Heading
        title="Dataset Hub"
        back={list.data.project}
        href={base.replace(/\/datasets$/, "")}
        subtitle="Import and manage the data in this project."
      />
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {actions.map(({ Icon, title, text, route, color }) => (
          <Link href={base + route} key={route} className="group">
            <Card className="h-full hover:border-accent transition p-5">
              <div className="flex justify-between items-start">
                <div
                  className={
                    "size-11 rounded-xl grid place-items-center " + color
                  }
                >
                  <Icon size={23} />
                </div>
                <ArrowUpRight
                  size={18}
                  className="text-subtle group-hover:text-accent"
                />
              </div>
              <h2 className="font-semibold mt-4">{title}</h2>
              <p className="text-subtle text-sm mt-1">{text}</p>
            </Card>
          </Link>
        ))}
      </div>
      <section className="mt-10">
        <div className="flex flex-wrap justify-between gap-4 items-center mb-5">
          <h2 className="font-semibold text-xl">
            Project datasets{" "}
            <span className="text-subtle font-medium text-sm ml-2">
              {list.data.items.length}
            </span>
          </h2>
          <label className="relative">
            <Search className="absolute top-3 left-3 text-subtle" size={16} />
            <input
              className={control + " pl-9"}
              aria-label="Search datasets"
              placeholder="Search datasets"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </label>
        </div>
        <Card className="p-0 overflow-hidden">
          {!items.length ? (
            <EmptyState
              title={search ? "No matching datasets" : "No datasets yet"}
              icon={<FolderOpen size={38} className="text-accent" />}
            >
              {search
                ? "Try a different search."
                : "Choose an import option above to get started."}
            </EmptyState>
          ) : (
            items.map(({ id, name, latest: v }) => (
              <div
                key={id}
                className="flex flex-wrap gap-4 items-center p-5 border-b last:border-none"
              >
                <FileSpreadsheet size={23} className="text-accent" />
                <div className="flex-1 min-w-36">
                  <Link
                    className="font-semibold hover:text-accent wrap-anywhere"
                    href={base + "/" + id}
                  >
                    {name}
                  </Link>
                  <div className="text-xs text-subtle mt-1.5">
                    {v.source.toUpperCase()} · v{v.number} ·{" "}
                    {bytes(v.parquet_bytes)}
                  </div>
                </div>
                <p className="text-sm text-subtle">{dimensions(v)}</p>
                <div className="flex flex-wrap gap-1">
                  <Button variant="outline" asChild>
                    <Link href={base + "/" + id + "/preview"}>Preview</Link>
                  </Button>
                  <Button variant="ghost" asChild>
                    <Link href={base + "/" + id + "/explore?version=" + v.id}>
                      Explore
                    </Link>
                  </Button>
                  <Button variant="ghost" asChild>
                    <Link href={base + "/" + id + "/train?version=" + v.id}>
                      Train
                    </Link>
                  </Button>
                  <Button variant="ghost" asChild>
                    <Link href={base + "/" + id + "/quality?version=" + v.id}>
                      Quality
                    </Link>
                  </Button>
                  <Button variant="ghost" asChild>
                    <Link href={base + "/" + id}>Details</Link>
                  </Button>
                </div>
              </div>
            ))
          )}
        </Card>
      </section>
    </>
  );
}
