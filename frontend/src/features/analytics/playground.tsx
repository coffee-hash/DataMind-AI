"use client";
import { useState, useRef } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery } from "@tanstack/react-query";
import { z } from "zod";
import {
  Bookmark,
  Check,
  Database,
  Play,
  Sparkles,
  Trash2,
} from "lucide-react";
import { Card, Skeleton } from "@/components/ui/primitives";
import { Button } from "@/components/ui/button";
import {
  Heading,
  Failure,
  control,
  detail,
  useScope,
  type Detail,
} from "@/features/datasets/shared";
import { api } from "@/lib/api/client";
import { catalog, insertColumn, result, saved, type Result } from "./contracts";
import { Results } from "./results";

export function SqlPlayground() {
  const { key, path, router } = useScope();
  const version = useSearchParams().get("version");
  const info = useQuery({
    queryKey: [...key, path, "sql", version],
    queryFn: () =>
      api(
        path + (version ? "?version=" + encodeURIComponent(version) : ""),
        detail,
      ),
  });
  if (info.error) return <Failure error={info.error} />;
  if (!info.data) return <Skeleton className="h-80" />;
  const data = info.data,
    v = data.selected;
  return (
    <>
      <Heading
        title="SQL Playground"
        subtitle={
          data.name +
          " · " +
          v.row_count.toLocaleString() +
          " rows · Private DuckDB session"
        }
        href={path + "/preview?version=" + v.id}
        back="Dataset preview"
      />
      <label className="flex gap-3 items-center text-sm mb-5">
        Dataset version
        <select
          className={control}
          value={v.id}
          onChange={(e) =>
            router.replace(path + "/sql?version=" + e.target.value)
          }
        >
          {data.versions.map((i) => (
            <option key={i.id} value={i.id}>
              Version {i.number}
            </option>
          ))}
        </select>
      </label>
      <Studio
        key={v.id}
        columns={data.columns}
        url={path + "/versions/" + v.id + "/analytics"}
      />
    </>
  );
}
type Action =
  | { kind: "ask" | "run" | "validate" | "save" }
  | { kind: "history" | "remove"; id: string };
function Studio({ url, columns }: { url: string; columns: Detail["columns"] }) {
  const { key, cache } = useScope();
  const queryKey = [...key, url];
  const index = useQuery({ queryKey, queryFn: () => api(url, catalog) });
  const [sql, setSql] = useState("SELECT *\nFROM dataset\nLIMIT 25"),
    [question, ask] = useState(""),
    [name, rename] = useState(""),
    [filter, search] = useState("");
  const [output, show] = useState<Result>(),
    [message, note] = useState("");
  const editor = useRef<HTMLTextAreaElement>(null);
  const action = useMutation({
    mutationFn: async (a: Action) => {
      note("");
      if (a.kind === "validate") {
        await api(url + "/validate", z.object({ sql: z.string() }), "POST", {
          sql,
        });
        note("Valid read-only query");
        return;
      }
      if (a.kind === "save") {
        await api(url + "/saved", saved, "POST", { sql, name });
        note("Query saved");
        rename("");
      } else if (a.kind === "remove") {
        await api(
          url + "/saved/" + a.id,
          z.object({ removed: z.boolean() }),
          "DELETE",
        );
        note("Saved query removed");
      } else {
        show(undefined);
        const run =
          a.kind === "history"
            ? await api(url + "/history/" + a.id, result)
            : await api(
                url + "/" + a.kind,
                result,
                "POST",
                a.kind === "ask" ? { question } : { sql },
              );
        show(run);
        setSql(run.sql);
        if (a.kind === "history") ask(run.question ?? "");
      }
      await cache.invalidateQueries({ queryKey });
    },
  });
  function edit(value: string) {
    setSql(value);
    show(undefined);
    note("");
    action.reset();
  }
  function insert(name: string) {
    const box = editor.current!;
    const next = insertColumn(sql, name, box.selectionStart, box.selectionEnd);
    edit(next.value);
    requestAnimationFrame(() => {
      box.focus();
      box.setSelectionRange(next.cursor, next.cursor);
    });
  }
  if (index.error) return <Failure error={index.error} />;
  if (!index.data) return <Skeleton className="h-80" />;
  const { provider, history, saved: bookmarks } = index.data;
  const busy = action.isPending;
  return (
    <div className="grid gap-5 items-start lg:grid-cols-[16rem_minmax(0,1fr)]">
      <aside className="grid gap-4 min-w-0">
        <Card className="p-4 space-y-3">
          <h2 className="flex items-center gap-2 font-semibold">
            <Database className="text-accent" size={17} />
            Schema explorer
          </h2>
          <p className="text-sm text-subtle">
            <code>dataset</code> · {columns.length} columns
          </p>
          <input
            className={control + " w-full"}
            aria-label="Find a column"
            placeholder="Find a column"
            value={filter}
            onChange={(e) => search(e.target.value)}
          />
          <div className="max-h-40 lg:max-h-80 overflow-y-auto divide-y">
            {columns
              .filter((c) =>
                c.name.toLowerCase().includes(filter.toLowerCase()),
              )
              .map((c) => (
                <button
                  title="Insert into SQL"
                  disabled={busy}
                  className="block w-full p-2 text-left text-sm break-all hover:bg-muted rounded-md"
                  key={c.name}
                  onClick={() => insert(c.name)}
                >
                  <span className="font-mono">{c.name}</span>
                  <span className="block text-xs text-subtle mt-1">
                    {c.dtype} · {c.null_count} missing
                  </span>
                </button>
              ))}
          </div>
        </Card>
        <Card className="p-4 space-y-3 text-sm">
          <details open>
            <summary className="cursor-pointer font-semibold">
              Saved queries · {bookmarks.length}
            </summary>
            {!bookmarks.length && (
              <p className="mt-2 text-subtle">Save SQL below to reuse it.</p>
            )}
            <div className="max-h-60 overflow-y-auto">
              {bookmarks.map((b) => (
                <div
                  key={b.id}
                  className="flex items-center justify-between gap-1 border-b py-1"
                >
                  <button
                    className="text-left break-all hover:text-accent"
                    disabled={busy}
                    onClick={() => {
                      edit(b.sql);
                      ask("");
                      editor.current?.focus();
                    }}
                  >
                    {b.name}
                  </button>
                  <Button
                    variant="ghost"
                    size="icon"
                    className="shrink-0"
                    aria-label={"Remove " + b.name}
                    disabled={busy}
                    onClick={() => action.mutate({ kind: "remove", id: b.id })}
                  >
                    <Trash2 />
                  </Button>
                </div>
              ))}
            </div>
          </details>
          <details>
            <summary className="cursor-pointer font-semibold">
              Query history · {history.length}
            </summary>
            {!history.length && (
              <p className="mt-2 text-subtle">No runs yet.</p>
            )}
            <div className="max-h-72 overflow-y-auto">
              {history.map((h) => (
                <button
                  key={h.id}
                  disabled={busy}
                  className="w-full text-left border-b py-3 hover:text-accent"
                  onClick={() => action.mutate({ kind: "history", id: h.id })}
                >
                  <span className="block truncate">{h.question ?? h.sql}</span>
                  <span className="text-xs text-subtle">
                    {new Date(h.created).toLocaleString()}
                  </span>
                </button>
              ))}
            </div>
          </details>
        </Card>
      </aside>
      <div className="min-w-0 grid gap-4">
        <Card className="space-y-4">
          <div className="flex flex-wrap justify-between items-center gap-2">
            <h2 className="font-semibold flex items-center gap-2">
              <Sparkles size={18} className="text-accent" />
              Ask a question
            </h2>
            <span className="bg-muted text-xs rounded-full px-3 py-1">
              {provider === "ollama"
                ? "AI · Ollama"
                : "Offline · Question templates"}
            </span>
          </div>
          <p className="text-sm text-subtle">
            {provider === "ollama"
              ? "Your question and column metadata go to the configured Ollama server."
              : "Use column names with “top 10 groups by measure”, “average measure by group” or “monthly measure trends”. Configure Ollama for broader questions."}
          </p>
          <form
            className="flex flex-wrap gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              action.mutate({ kind: "ask" });
            }}
          >
            <input
              aria-label="Analytics question"
              className={control + " grow basis-64"}
              placeholder="Ask about this dataset…"
              maxLength={1000}
              disabled={busy}
              value={question}
              onChange={(e) => ask(e.target.value)}
            />
            <Button disabled={busy || !question.trim()}>Ask and run</Button>
          </form>
          <div className="flex flex-wrap gap-2">
            {["Count missing values by column", "How many rows?"].map((q) => (
              <button
                key={q}
                disabled={busy}
                className="rounded-full border px-3 py-1 text-xs text-subtle hover:text-accent"
                onClick={() => ask(q)}
              >
                {q}
              </button>
            ))}
          </div>
        </Card>
        <Card className="space-y-3">
          <div className="flex items-center justify-between gap-2">
            <label className="font-semibold" htmlFor="sql-editor">
              SQL editor
            </label>
            <span className="text-xs text-subtle">
              SELECT only · 1,000 rows
            </span>
          </div>
          <textarea
            spellCheck={false}
            id="sql-editor"
            className="w-full rounded-xl bg-slate-950 p-4 font-mono text-sm leading-6 text-sky-100 resize-y"
            rows={6}
            maxLength={24000}
            ref={editor}
            disabled={busy}
            value={sql}
            onChange={(e) => edit(e.target.value)}
          />
          <div className="flex gap-2 flex-wrap">
            <Button
              disabled={busy || !sql.trim()}
              onClick={() => action.mutate({ kind: "run" })}
            >
              <Play />
              Run SQL
            </Button>
            <Button
              variant="outline"
              disabled={busy || !sql.trim()}
              onClick={() => action.mutate({ kind: "validate" })}
            >
              <Check />
              Validate
            </Button>
          </div>
          <form
            className="flex gap-2 flex-wrap border-t pt-3"
            onSubmit={(e) => {
              e.preventDefault();
              action.mutate({ kind: "save" });
            }}
          >
            <input
              aria-label="Query name"
              className={control + " grow basis-36"}
              maxLength={100}
              placeholder="Query name"
              value={name}
              disabled={busy}
              onChange={(e) => rename(e.target.value)}
            />
            <Button
              variant="outline"
              disabled={busy || !name.trim() || !sql.trim()}
            >
              <Bookmark />
              Save query
            </Button>
          </form>
          <p role="status" className="text-sm text-accent">
            {busy ? "Working…" : message}
          </p>
          <Failure error={action.error} />
        </Card>
        {output && <Results key={output.id} data={output} url={url} />}
      </div>
    </div>
  );
}
