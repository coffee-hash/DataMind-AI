"use client";
import {
  Database,
  Server,
  RefreshCw,
  FolderOpen,
  SlidersHorizontal,
  CheckCircle2,
  CircleAlert,
} from "lucide-react";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { Dialog } from "radix-ui";
import Link from "next/link";
import { useIdentity } from "@/features/auth/session";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Modal } from "@/components/ui/modal";
import { Field, Form } from "@/components/ui/form";
import { Card, Skeleton, EmptyState } from "@/components/ui/primitives";
import { ErrorState, notify } from "@/components/feedback";
import { useHealth } from "@/lib/query/health";
import { useWorkspace } from "@/stores/workspace";

const settings = z.object({
  seconds: z.number({ error: "Enter a number" }).int().min(5).max(300),
});
function IntervalForm({ onSave }: { onSave: () => void }) {
  const { interval, setIntervalSeconds } = useWorkspace();
  const form = useForm<z.infer<typeof settings>>({
    resolver: zodResolver(settings),
    defaultValues: { seconds: interval },
  });
  return (
    <Form {...form}>
      <form
        noValidate
        onSubmit={form.handleSubmit(({ seconds }) => {
          setIntervalSeconds(seconds);
          onSave();
          notify.success("Refresh interval updated");
        })}
      >
        <Field
          type="number"
          min={5}
          max={300}
          label="Interval in seconds"
          {...form.register("seconds", { valueAsNumber: true })}
          error={form.formState.errors.seconds?.message}
        />
        <div className="flex gap-3 justify-end mt-6">
          <Dialog.Close asChild>
            <Button type="button" variant="outline">
              Cancel
            </Button>
          </Dialog.Close>
          <Button>Save</Button>
        </div>
      </form>
    </Form>
  );
}
function HealthCard({
  db = false,
  query,
}: {
  db?: boolean;
  query: ReturnType<typeof useHealth>;
}) {
  const Icon = db ? Database : Server;
  return (
    <Card>
      <div className="flex items-center gap-3 mb-7">
        <div
          className={
            "size-11 grid place-items-center rounded-xl " +
            (db ? "bg-violet-100 text-violet-600" : "bg-blue-100 text-blue-600")
          }
        >
          <Icon size={22} />
        </div>
        <div>
          <h3 className="font-semibold">{db ? "PostgreSQL" : "FastAPI"}</h3>
          <p className="text-sm text-subtle">
            {db ? "Database" : "Application API"}
          </p>
        </div>
      </div>
      <div aria-live="polite">
        {query.isPending ? (
          <div role="status">
            <span className="sr-only">Checking service</span>
            <Skeleton className="h-6 w-32" />
          </div>
        ) : query.isError ? (
          <>
            <p className="flex gap-2 items-center font-semibold text-danger mb-2">
              <CircleAlert size={18} />
              Check failed
            </p>
            <ErrorState
              retry={() => void query.refetch()}
              message={query.error.message}
            />
          </>
        ) : (
          <p className="flex items-center gap-2 font-semibold text-emerald-700 dark:text-emerald-400">
            <CheckCircle2 size={19} />
            {db ? "Connected" : "Operational"}
          </p>
        )}
      </div>
      <p className="text-subtle text-xs mt-3">
        {query.isFetching
          ? "Checking…"
          : "Last checked " +
            new Date(
              Math.max(query.dataUpdatedAt, query.errorUpdatedAt),
            ).toLocaleTimeString()}
      </p>
    </Card>
  );
}
export default function Dashboard() {
  const user = useIdentity().data;
  const api = useHealth("/health");
  const db = useHealth("/health/db");
  const interval = useWorkspace((s) => s.interval);
  const [open, setOpen] = useState(false);
  const checking = api.isFetching || db.isFetching;
  async function refresh() {
    const results = await Promise.all([api.refetch(), db.refetch()]);
    if (results.some((r) => r.isError)) notify.error("A health check failed");
    else notify.success("Both services are healthy");
  }
  return (
    <>
      <h1 className="text-3xl md:text-4xl tracking-[-.05em] font-bold">
        Dashboard
      </h1>
      <section className="my-9">
        <div className="flex flex-wrap items-center justify-between mb-5 gap-4">
          <div>
            <h2 className="font-semibold text-xl">System health</h2>
            <p className="text-sm text-subtle mt-1">
              Checks every {interval} seconds while this tab is active.
            </p>
          </div>
          <div className="flex gap-2">
            <Modal
              open={open}
              onOpenChange={setOpen}
              title="Automatic refresh"
              description="Choose 5 to 300 seconds for this session."
              trigger={
                <Button
                  variant="outline"
                  size="icon"
                  aria-label="Refresh settings"
                >
                  <SlidersHorizontal />
                </Button>
              }
            >
              <IntervalForm onSave={() => setOpen(false)} />
            </Modal>
            <Button onClick={refresh} disabled={checking}>
              <RefreshCw className={checking ? "animate-spin" : ""} />
              Refresh
            </Button>
          </div>
        </div>
        <div className="grid sm:grid-cols-2 gap-5">
          <HealthCard query={api} />
          <HealthCard db query={db} />
        </div>
      </section>
      <Card>
        <EmptyState
          icon={<FolderOpen className="text-accent" size={34} />}
          title={user ? "Your private workspace" : "Private projects"}
        >
          {user
            ? "Create and manage your projects."
            : "Sign in to create and manage your projects."}
          <div className="mt-4 flex gap-3 justify-center">
            <Button asChild>
              <Link href={user ? "/projects" : "/sign-in"}>
                {user ? "View projects" : "Sign in"}
              </Link>
            </Button>
            {!user && (
              <Button asChild variant="outline">
                <Link href="/register">Create account</Link>
              </Button>
            )}
          </div>
        </EmptyState>
      </Card>
    </>
  );
}
