"use client";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { Download, FileText, Trash2, Eye, Save } from "lucide-react";
import { Card, Skeleton, EmptyState } from "@/components/ui/primitives";
import { Button } from "@/components/ui/button";
import { Modal } from "@/components/ui/modal";
import { notify } from "@/components/feedback";
import {
  useScope,
  Heading,
  Failure,
  control,
} from "@/features/datasets/shared";
import { api, downloadFile, postStream } from "@/lib/api/client";
import { Preview, snapshot } from "./preview";

const catalog = z.object({
  templates: z.record(z.string(), z.array(z.string())),
  sections: z.record(z.string(), z.string()),
  versions: z.array(
    z.object({ id: z.uuid(), name: z.string(), number: z.number() }),
  ),
  models: z.array(
    z.object({
      id: z.uuid(),
      algorithm: z.string(),
      job: z.uuid(),
      version_id: z.uuid(),
    }),
  ),
  history: z.array(
    z.object({ id: z.uuid(), title: z.string(), created_at: z.string() }),
  ),
});

function Checks({ items, selected, change, max = Infinity }) {
  return (
    <div className="grid gap-2 max-h-64 overflow-y-auto text-sm">
      {items.map(([id, label]) => (
        <label className="flex gap-2 items-start wrap-anywhere" key={id}>
          <input
            type="checkbox"
            className="mt-1"
            checked={selected.includes(id)}
            disabled={!selected.includes(id) && selected.length >= max}
            onChange={(e) =>
              change(
                e.target.checked
                  ? [...selected, id]
                  : selected.filter((i) => i !== id),
              )
            }
          />
          {label}
        </label>
      ))}
    </div>
  );
}
function Builder({ data, generate }) {
  const first = Object.keys(data.templates)[0];
  const [spec, set] = useState({
    title: "Project report",
    template: first,
    sections: data.templates[first],
    versions: data.versions.slice(0, 1).map((v) => v.id),
    models: [],
    summary: "",
    ai_summary: false,
  });
  const update = (patch) => set({ ...spec, ...patch });
  const names = Object.fromEntries(
    data.versions.map((v) => [v.id, v.name + " · v" + v.number]),
  );
  const models = data.models.filter((m) =>
    spec.versions.includes(m.version_id),
  );
  if (!data.versions.length)
    return (
      <Card>
        <EmptyState title="No datasets yet" icon={<FileText />}>
          Import a dataset in the Dataset Hub to create a report.
        </EmptyState>
      </Card>
    );
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        generate(spec);
      }}
      className="space-y-5"
    >
      <Card className="grid gap-5 text-sm font-medium">
        <label>
          Report title
          <input
            className={control + " block w-full mt-2"}
            maxLength={160}
            required
            value={spec.title}
            onChange={(e) => update({ title: e.target.value })}
          />
        </label>
        <label>
          Template
          <select
            className={control + " block w-full mt-2"}
            value={spec.template}
            onChange={(e) =>
              update({
                template: e.target.value,
                sections: data.templates[e.target.value],
              })
            }
          >
            {Object.keys(data.templates).map((t) => (
              <option key={t}>{t}</option>
            ))}
          </select>
        </label>
        {spec.sections.includes("summary") && (
          <>
            <label>
              Executive summary
              <textarea
                className={control + " block w-full mt-2 min-h-28 py-2"}
                placeholder="Leave blank for an automatic summary of measured results."
                value={spec.summary}
                maxLength={4000}
                onChange={(e) => update({ summary: e.target.value })}
              />
            </label>
            {spec.summary.trim() && (
              <label>
                <input
                  type="checkbox"
                  checked={spec.ai_summary}
                  onChange={(e) => update({ ai_summary: e.target.checked })}
                />{" "}
                Label as AI-generated interpretation
              </label>
            )}
          </>
        )}
      </Card>
      <Card className="space-y-4">
        <h2 className="font-semibold">
          Dataset versions · {spec.versions.length}/5
        </h2>
        <Checks
          items={Object.entries(names)}
          selected={spec.versions}
          max={5}
          change={(versions) =>
            update({
              versions,
              models: models
                .filter(
                  (m) =>
                    versions.includes(m.version_id) &&
                    spec.models.includes(m.id),
                )
                .map((m) => m.id),
            })
          }
        />
        <h2 className="font-semibold">
          Trained models · {spec.models.length}/20
        </h2>
        {models.length ? (
          <Checks
            items={models.map((m) => [
              m.id,
              m.algorithm +
                " · " +
                names[m.version_id] +
                " · run " +
                m.job.slice(0, 8),
            ])}
            selected={spec.models}
            max={20}
            change={(models) => update({ models })}
          />
        ) : (
          <p className="text-sm text-subtle">
            No completed models for this selection.
          </p>
        )}
      </Card>
      <Card className="space-y-4">
        <div className="flex gap-3 text-sm">
          <h2 className="mr-auto font-semibold">
            Sections ({spec.sections.length})
          </h2>
          <button
            type="button"
            className="text-accent"
            onClick={() => update({ sections: Object.keys(data.sections) })}
          >
            Select all
          </button>
          <button type="button" onClick={() => update({ sections: [] })}>
            Clear
          </button>
        </div>
        <Checks
          items={Object.entries(data.sections)}
          selected={spec.sections}
          change={(sections) => update({ sections })}
        />
      </Card>
      <Button
        disabled={
          !spec.title.trim() || !spec.versions.length || !spec.sections.length
        }
      >
        <Eye />
        Preview report
      </Button>
    </form>
  );
}

function Studio({ data, path, refresh }) {
  const [report, show] = useState(null),
    [error, fail] = useState(null),
    [busy, setBusy] = useState(null),
    [remove, setRemove] = useState(null);
  async function run(stage, fn) {
    fail(null);
    setBusy({ stage });
    try {
      await fn();
    } catch (e) {
      fail(e);
    } finally {
      setBusy(null);
    }
  }
  function generate(spec) {
    run("Starting preview", async () => {
      let result;
      await postStream(path + "/preview", spec, ({ event, data }) => {
        if (event === "progress") setBusy(data);
        if (event === "error") throw Error(data);
        if (event === "complete") result = snapshot.parse(data);
      });
      if (!result) throw Error("Preview interrupted. Please retry.");
      show(result);
      window.scrollTo(0, 0);
    });
  }
  const url = path + "/" + report?.id;
  return (
    <>
      {busy && (
        <Card role="status" className="mb-4 sticky top-20 z-10">
          {busy.stage}
          <progress
            className="block w-full mt-2"
            value={busy.percent}
            max={100}
          />
        </Card>
      )}
      <Failure error={error} />
      <fieldset disabled={!!busy} className="min-w-0">
        <div hidden={!!report}>
          <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_320px]">
            <Builder data={data} generate={generate} />
            <Card className="h-fit space-y-4 min-w-0">
              <h2 className="font-semibold">Report history</h2>
              {!data.history.length && (
                <p className="text-sm text-subtle">
                  Saved reports will appear here.
                </p>
              )}
              {data.history.map((h) => (
                <div
                  key={h.id}
                  className="flex items-center gap-2 border-t pt-3"
                >
                  <button
                    className="text-left text-sm grow wrap-anywhere font-medium hover:text-accent"
                    onClick={() =>
                      run("Opening report", async () => {
                        show(await api(path + "/" + h.id, snapshot));
                        window.scrollTo(0, 0);
                      })
                    }
                  >
                    {h.title}
                    <span className="block text-subtle text-xs mt-1">
                      {new Date(h.created_at).toLocaleString()}
                    </span>
                  </button>
                  <Modal
                    open={remove === h.id}
                    onOpenChange={(v) => setRemove(v ? h.id : null)}
                    trigger={
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={"Delete " + h.title}
                      >
                        <Trash2 />
                      </Button>
                    }
                    title="Delete report?"
                    description="This removes the saved snapshot from report history."
                  >
                    <Button
                      onClick={() => {
                        setRemove(null);
                        run("Removing report", async () => {
                          await api(
                            path + "/" + h.id,
                            z.object({ deleted: z.boolean() }),
                            "DELETE",
                          );
                          await refresh();
                        });
                      }}
                    >
                      Delete report
                    </Button>
                  </Modal>
                </div>
              ))}
            </Card>
          </div>
        </div>
        {report && (
          <>
            <div className="flex flex-wrap gap-2 mb-5">
              <Button variant="outline" onClick={() => show(null)}>
                Back to builder
              </Button>
              {!report.saved ? (
                <Button
                  onClick={() =>
                    run("Saving report", async () => {
                      show(await api(url + "/save", snapshot, "POST"));
                      await refresh();
                      notify.success("Report saved");
                    })
                  }
                >
                  <Save />
                  Save report
                </Button>
              ) : (
                ["pdf", "html", "xlsx", "csv", "ipynb"]
                  .filter(
                    (ext) =>
                      ext !== "csv" ||
                      report.document.sections.some((s) =>
                        s.blocks.some((b) => b.columns.length),
                      ),
                  )
                  .map((ext) => (
                    <Button
                      variant="outline"
                      key={ext}
                      onClick={() =>
                        run("Exporting " + ext.toUpperCase(), () =>
                          downloadFile(
                            url + "/download/" + ext,
                            "report." + ext,
                          ),
                        )
                      }
                    >
                      <Download />
                      {ext.toUpperCase()}
                    </Button>
                  ))
              )}
            </div>
            <Preview doc={report.document} />
          </>
        )}
      </fieldset>
    </>
  );
}
export function Reports() {
  const { base, key } = useScope();
  const path = base.replace(/\/datasets$/, "/reports");
  const query = useQuery({
    queryKey: [...key, "reports"],
    queryFn: () => api(path, catalog),
    staleTime: 0,
  });
  return (
    <>
      <Heading
        title="Reports"
        subtitle="Build a snapshot from project data and compare models within each training run."
        href={base}
      />
      <Failure error={query.error} />
      {query.isPending ? (
        <Skeleton className="h-64" />
      ) : (
        query.data && (
          <Studio
            key={path}
            data={query.data}
            path={path}
            refresh={query.refetch}
          />
        )
      )}
    </>
  );
}
