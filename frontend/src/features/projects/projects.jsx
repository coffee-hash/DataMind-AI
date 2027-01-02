"use client";
import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import {
  ArrowLeft,
  ArrowUpRight,
  Folder,
  Database,
  FolderPlus,
  LockKeyhole,
  Plus,
  Trash2,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/form";
import { Card, EmptyState, Skeleton } from "@/components/ui/primitives";
import { Modal } from "@/components/ui/modal";
import { ErrorState, notify } from "@/components/feedback";
import { api } from "@/lib/api/client";
import { useIdentity } from "@/features/auth/session";
const fields = z.object({
  name: z.string().trim().min(1, "Enter a name").max(100),
  description: z.string().trim().max(1000),
});
const project = fields.extend({
  id: z.uuid(),
  created_at: z.string(),
  updated_at: z.string(),
});
const page = z.object({
  items: z.array(project),
  next_cursor: z.uuid().nullable(),
});
function useKey() {
  const user = useIdentity().data;
  return ["private", user?.id, "projects"];
}
export function Projects() {
  const key = useKey();
  const list = useInfiniteQuery({
    queryKey: key,
    initialPageParam: null,
    queryFn: ({ pageParam }) =>
      api("/projects" + (pageParam ? "?cursor=" + pageParam : ""), page),
    getNextPageParam: (last) => last.next_cursor,
  });
  const items = list.data?.pages.flatMap((p) => p.items);
  return (
    <>
      <div className="mb-8 flex flex-wrap justify-between items-center gap-5">
        <div>
          <h1 className="font-bold text-3xl tracking-tight">My projects</h1>
          <p className="text-subtle mt-2 text-sm">
            Only you can access these projects.
          </p>
        </div>
        <Button asChild>
          <Link href="/projects/new">
            <Plus />
            New project
          </Link>
        </Button>
      </div>
      {list.isPending ? (
        <Skeleton className="h-64" />
      ) : list.error ? (
        <ErrorState
          message={list.error.message}
          retry={() => void list.refetch()}
        />
      ) : items?.length ? (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
          {items.map((item) => (
            <Link key={item.id} href={"/projects/" + item.id} className="group">
              <Card className="flex flex-col h-full hover:border-accent transition">
                <div className="flex items-center justify-between">
                  <span className="size-11 bg-blue-500/10 text-accent rounded-xl grid place-items-center">
                    <Folder size={22} />
                  </span>
                  <ArrowUpRight
                    className="text-subtle group-hover:text-accent"
                    size={18}
                  />
                </div>
                <h2 className="mt-5 font-semibold text-lg wrap-anywhere">
                  {item.name}
                </h2>
                <p className="mt-2 text-sm text-subtle line-clamp-3 wrap-anywhere">
                  {item.description || "No description"}
                </p>
                <div className="mt-auto pt-6 text-xs text-subtle flex gap-1 items-center">
                  <LockKeyhole size={13} />
                  Private · Updated{" "}
                  {new Date(item.updated_at).toLocaleDateString()}
                </div>
              </Card>
            </Link>
          ))}
        </div>
      ) : (
        <Card>
          <EmptyState
            icon={<FolderPlus size={44} className="text-accent" />}
            title="Create your first project"
          >
            Give your work a name and a private home.
            <div className="pt-5">
              <Button asChild>
                <Link href="/projects/new">Create project</Link>
              </Button>
            </div>
          </EmptyState>
        </Card>
      )}
      {list.hasNextPage && (
        <Button
          className="mt-6"
          variant="outline"
          disabled={list.isFetchingNextPage}
          onClick={() => void list.fetchNextPage()}
        >
          Load more
        </Button>
      )}
    </>
  );
}
function Back() {
  return (
    <Link
      href="/projects"
      className="text-accent text-sm font-medium flex gap-2 items-center mb-6"
    >
      <ArrowLeft size={16} />
      All projects
    </Link>
  );
}
function ProjectForm({ item = null }) {
  const key = useKey();
  const router = useRouter();
  const cache = useQueryClient();
  const form = useForm({
    resolver: zodResolver(fields),
    defaultValues: {
      name: item?.name ?? "",
      description: item?.description ?? "",
    },
  });
  const submit = useMutation({
    /** @param {{name:string,description?:string}} body */
    mutationFn: (body) =>
      api(
        item ? "/projects/" + item.id : "/projects",
        project,
        item ? "PATCH" : "POST",
        body,
      ),
    onSuccess: (data) => {
      cache.setQueryData([...key, data.id], data);
      void cache.invalidateQueries({ queryKey: key, exact: true });
      notify.success(item ? "Project updated" : "Project created");
      if (!item) router.replace("/projects/" + data.id);
    },
  });
  return (
    <Card>
      <form
        className="grid gap-6"
        onSubmit={form.handleSubmit((data) => submit.mutate(data))}
      >
        <Field
          {...form.register("name")}
          label="Project name"
          required
          maxLength={100}
          placeholder="Name your project"
          error={form.formState.errors.name?.message}
        />
        <label className="grid gap-2 text-sm font-medium">
          Description (optional)
          <textarea
            className="border rounded-lg bg-background p-3 font-normal"
            rows={5}
            maxLength={1000}
            placeholder="What would you like to investigate?"
            {...form.register("description")}
          />
        </label>
        {submit.error && (
          <p className="text-danger wrap-anywhere" role="alert">
            {submit.error.message}
          </p>
        )}
        <div className="flex flex-wrap gap-3">
          <Button disabled={submit.isPending}>
            {item ? "Save changes" : "Create project"}
          </Button>
          <Button asChild variant="outline">
            <Link href="/projects">Cancel</Link>
          </Button>
        </div>
      </form>
    </Card>
  );
}
export function CreateProject() {
  return (
    <div className="max-w-2xl">
      <Back />
      <h1 className="text-3xl font-bold tracking-tight mb-6">New project</h1>
      <ProjectForm />
    </div>
  );
}
export function ProjectDetails({ id }) {
  const key = useKey();
  const router = useRouter();
  const cache = useQueryClient();
  const [open, setOpen] = useState(false);
  const path = "/projects/" + encodeURIComponent(id);
  const detail = useQuery({
    queryKey: [...key, id],
    queryFn: () => api(path, project),
    enabled: z.uuid().safeParse(id).success,
  });
  const remove = useMutation({
    mutationFn: () => api(path, z.null(), "DELETE"),
    onSuccess: () => {
      setOpen(false);
      void cache.invalidateQueries({ queryKey: key, exact: true });
      router.replace("/projects");
      notify.success("Project deleted");
    },
  });
  const item = detail.data;
  return (
    <div className="max-w-2xl">
      <Back />
      {!detail.isEnabled ? (
        <p>Project not found.</p>
      ) : detail.isPending ? (
        <Skeleton className="h-60" />
      ) : detail.error ? (
        <ErrorState
          message={detail.error.message}
          retry={() => void detail.refetch()}
        />
      ) : (
        item && (
          <>
            <h1 className="font-bold text-3xl tracking-tight wrap-anywhere">
              {item.name}
            </h1>
            <p className="flex gap-2 items-center text-sm text-subtle mt-2 mb-7">
              <LockKeyhole size={14} />
              Private · Created {new Date(item.created_at).toLocaleDateString()}
            </p>
            <Card className="mb-5 flex gap-4 flex-wrap justify-between items-center">
              <div className="flex items-center gap-3 font-semibold">
                <Database className="text-accent" />
                Dataset Hub
              </div>
              <Button asChild variant="outline">
                <Link href={"/projects/" + item.id + "/reports"}>
                  Open reports <ArrowUpRight />
                </Link>
              </Button>
              <Button asChild>
                <Link href={"/projects/" + item.id + "/datasets"}>
                  Open datasets <ArrowUpRight />
                </Link>
              </Button>
            </Card>
            <ProjectForm item={item} />
            <Modal
              open={open}
              onOpenChange={setOpen}
              title="Delete project?"
              description="This permanently deletes the project and all its datasets and versions. This action cannot be undone."
              trigger={
                <Button className="mt-6 text-danger" variant="outline">
                  <Trash2 />
                  Delete project
                </Button>
              }
            >
              <p className="font-semibold mb-6 wrap-anywhere">{item.name}</p>
              {remove.error && (
                <p role="alert" className="text-danger">
                  {remove.error.message}
                </p>
              )}
              <div className="flex gap-3">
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
          </>
        )
      )}
    </div>
  );
}
