"use client";
import { useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useInfiniteQuery, useMutation, useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { Plus, Send, Trash2, Pencil, MessagesSquare } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, Skeleton } from "@/components/ui/primitives";
import { Modal } from "@/components/ui/modal";
import {
  Heading,
  Failure,
  control,
  detail,
  useScope,
} from "@/features/datasets/shared";
import { api, postStream } from "@/lib/api/client";
import { catalog, conversation, history, event } from "./contracts";
import { ResponseCard } from "./response";
export function Assistant() {
  const { key, path, router } = useScope();
  const version = useSearchParams().get("version");
  const info = useQuery({
    queryKey: [...key, path, "assistant", version],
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
        title="AI assistant"
        subtitle={
          data.name +
          " · " +
          v.row_count.toLocaleString() +
          " rows · Version-scoped conversation"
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
            router.replace(path + "/assistant?version=" + e.target.value)
          }
        >
          {data.versions.map((i) => (
            <option key={i.id} value={i.id}>
              Version {i.number}
            </option>
          ))}
        </select>
      </label>
      <Chat
        key={v.id}
        url={path + "/versions/" + v.id + "/assistant"}
        training={path + "/train?version=" + v.id}
        field={data.columns[0]?.name}
      />
    </>
  );
}
type Action =
  | { kind: "send"; question: string }
  | { kind: "rename"; name: string }
  | { kind: "delete" }
  | { kind: "confirm"; id: string };

function Chat({
  url,
  training,
  field,
}: {
  url: string;
  training: string;
  field: string;
}) {
  const { key, cache } = useScope();
  const listKey = [...key, url];
  const list = useQuery({
    queryKey: listKey,
    queryFn: () => api(url, catalog),
  });
  const [cid, pick] = useState(""),
    [question, write] = useState(""),
    [draft, stream] = useState(""),
    [stage, status] = useState("");
  const [renaming, rename] = useState(false),
    [removing, remove] = useState(false);
  const panel = useRef<HTMLDivElement>(null);
  const selected = list.data?.items.find((c) => c.id === cid);
  const thread = url + "/" + cid;
  const pages = useInfiniteQuery({
    queryKey: [...listKey, cid],
    initialPageParam: null as number | null,
    enabled: !!cid,
    queryFn: ({ pageParam }) =>
      api(thread + (pageParam ? "?before=" + pageParam : ""), history),
    getNextPageParam: (last) => last.before,
  });
  const items =
    pages.data?.pages
      .slice()
      .reverse()
      .flatMap((p) => p.messages) ?? [];
  function bottom() {
    requestAnimationFrame(() => {
      if (panel.current) panel.current.scrollTop = panel.current.scrollHeight;
    });
  }
  const action = useMutation({
    mutationFn: async (a: Action) => {
      if (a.kind === "rename") {
        await api(thread, conversation, "PATCH", { title: a.name });
        rename(false);
      } else if (a.kind === "delete") {
        await api(thread, z.object({ removed: z.boolean() }), "DELETE");
        cache.removeQueries({ queryKey: [...listKey, cid] });
        pick("");
        remove(false);
        write("");
      } else if (a.kind === "confirm") {
        await api(
          thread + "/messages/" + a.id + "/confirm",
          z.object({ job: z.uuid() }),
          "POST",
          { confirm: true },
        );
        await cache.invalidateQueries({ queryKey: key });
      } else {
        let id = cid;
        if (!id) {
          const c = await api(url, conversation, "POST", {
            title: Array.from(a.question).slice(0, 68).join(""),
          });
          id = c.id;
          pick(id);
          await cache.invalidateQueries({ queryKey: listKey, exact: true });
        }
        status("Preparing your answer…");
        stream("");
        bottom();
        let done = false;
        await postStream(
          url + "/" + id + "/messages",
          { question: a.question },
          (raw) => {
            const ev = event.parse(raw);
            if (ev.event === "error") throw Error(ev.data);
            if (ev.event === "status") status(ev.data);
            if (ev.event === "delta") stream((s) => s + ev.data);
            if (ev.event === "complete") done = true;
            bottom();
          },
        );
        if (!done)
          throw Error(
            "The response was interrupted. Reopen the conversation to check for a saved answer.",
          );
        write("");
      }
      await cache.invalidateQueries({ queryKey: listKey });
    },
    onSettled: () => {
      status("");
      stream("");
      bottom();
    },
  });
  const busy = action.isPending;
  const choose = (id: string) => {
    pick(id);
    write("");
    action.reset();
    rename(false);
    remove(false);
  };
  if (list.error) return <Failure error={list.error} />;
  if (!list.data) return <Skeleton className="h-80" />;
  const suggestions = [
    "What problems exist in my dataset?",
    "How should I handle missing values?",
    "Which model performed best?",
    "Which features influence my predictions?",
    "Summarize my complete project",
    "Statistics for " + field,
  ];
  return (
    <div className="grid lg:grid-cols-[15rem_minmax(0,1fr)] items-start gap-4">
      <Card className="p-4 space-y-4 min-w-0">
        <Button className="w-full" disabled={busy} onClick={() => choose("")}>
          <Plus />
          New conversation
        </Button>
        <h2 className="font-semibold text-sm">Conversations</h2>
        <div className="max-h-36 lg:max-h-[55vh] overflow-y-auto space-y-1">
          {list.data.items.map((c) => (
            <button
              className={
                "flex w-full text-sm text-left items-center gap-2 p-2 rounded-lg hover:bg-muted " +
                (cid === c.id ? "bg-blue-500/10 text-accent" : "")
              }
              key={c.id}
              disabled={busy}
              aria-current={cid === c.id}
              onClick={() => choose(c.id)}
            >
              <MessagesSquare className="shrink-0" size={15} />
              <span className="truncate">{c.title}</span>
            </button>
          ))}
          {!list.data.items.length && (
            <p className="text-sm text-subtle">
              Ask a question to start a conversation.
            </p>
          )}
        </div>
        <p className="text-xs leading-5 text-subtle">
          Local retrieval · {list.data.embedding}
          <br />
          {list.data.provider === "offline"
            ? "Offline · Guided questions"
            : "Local AI · Ollama"}
        </p>
      </Card>
      <Card className="min-w-0 p-4 sm:p-6 space-y-4">
        <div className="flex items-center gap-2 border-b pb-3">
          <h2 className="font-semibold truncate mr-auto">
            {selected?.title ?? "Ask about this dataset"}
          </h2>
          {selected && (
            <>
              <Modal
                title="Rename conversation"
                description="Choose a name for this thread."
                open={renaming}
                onOpenChange={rename}
                trigger={
                  <Button
                    disabled={busy}
                    variant="ghost"
                    size="icon"
                    aria-label="Rename conversation"
                  >
                    <Pencil />
                  </Button>
                }
              >
                <form
                  className="space-y-3 mt-3"
                  onSubmit={(e) => {
                    e.preventDefault();
                    const name = String(
                      new FormData(e.currentTarget).get("name"),
                    ).trim();
                    if (name) action.mutate({ kind: "rename", name });
                  }}
                >
                  <input
                    className={control + " w-full"}
                    name="name"
                    aria-label="Conversation title"
                    required
                    maxLength={100}
                    defaultValue={selected.title}
                  />
                  <Button disabled={busy}>Save name</Button>
                  <Failure error={action.error} />
                </form>
              </Modal>
              <Modal
                title="Delete conversation?"
                description="This permanently removes the messages and tool history. Training jobs are preserved."
                open={removing}
                onOpenChange={remove}
                trigger={
                  <Button
                    disabled={busy}
                    variant="ghost"
                    size="icon"
                    aria-label="Delete conversation"
                  >
                    <Trash2 />
                  </Button>
                }
              >
                <Button
                  className="mt-4"
                  disabled={busy}
                  onClick={() => action.mutate({ kind: "delete" })}
                >
                  Delete permanently
                </Button>
                <Failure error={action.error} />
              </Modal>
            </>
          )}
        </div>
        <div
          ref={panel}
          className="space-y-5 min-w-0 max-h-[60vh] overflow-auto pr-1 text-sm"
        >
          {pages.hasNextPage && (
            <Button
              variant="outline"
              disabled={busy || pages.isFetching}
              onClick={() => pages.fetchNextPage()}
            >
              Earlier messages
            </Button>
          )}
          {cid && pages.isPending && <Skeleton className="h-32" />}
          <Failure error={pages.error} />
          {!items.length && !busy && !pages.isFetching && (
            <div className="py-3 space-y-4">
              <h3 className="text-xl font-semibold">Explore your data</h3>
              <p className="text-subtle leading-6">
                Answers use this version’s statistics and saved analyses. Open
                Sources to check the evidence. Training requires your
                confirmation.
              </p>
              <div className="grid sm:grid-cols-2 gap-2">
                {suggestions.map((q) => (
                  <button
                    key={q}
                    className="rounded-xl p-3 border text-left hover:bg-muted wrap-anywhere"
                    onClick={() => action.mutate({ kind: "send", question: q })}
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          )}
          {items.map((m, i) => (
            <ResponseCard
              key={m.id}
              m={m}
              training={training}
              busy={busy}
              latest={i === items.length - 1}
              confirm={() => action.mutate({ kind: "confirm", id: m.id })}
            />
          ))}
          {busy && action.variables?.kind === "send" && (
            <div role="status" className="space-y-2 wrap-anywhere">
              <p className="text-subtle">{action.variables.question}</p>
              <p className="text-accent">{stage || "Starting…"}</p>
              <p className="whitespace-pre-wrap">{draft}</p>
            </div>
          )}
        </div>
        <Failure error={action.error} />
        <form
          className="flex items-end gap-2 bg-muted rounded-xl border p-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (question.trim() && !busy)
              action.mutate({ kind: "send", question: question.trim() });
          }}
        >
          <textarea
            rows={2}
            className="text-sm w-full p-2 min-w-0 resize-y"
            placeholder="Ask about missing data, a column or a model…"
            aria-label="Message assistant"
            maxLength={1000}
            value={question}
            disabled={busy}
            onChange={(e) => write(e.target.value)}
            onKeyDown={(e) => {
              if (
                e.key === "Enter" &&
                !e.shiftKey &&
                !e.nativeEvent.isComposing
              ) {
                e.preventDefault();
                e.currentTarget.form?.requestSubmit();
              }
            }}
          />
          <Button
            aria-label="Send message"
            disabled={busy || !question.trim()}
            size="icon"
            className="shrink-0"
          >
            <Send />
          </Button>
        </form>
      </Card>
    </div>
  );
}
