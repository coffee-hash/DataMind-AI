"use client";
import { type FormEvent } from "react";
import Link from "next/link";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";
import { MonitorSmartphone, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/form";
import { Card, Skeleton } from "@/components/ui/primitives";
import { ErrorState, notify } from "@/components/feedback";
import { api } from "@/lib/api/client";
import { profile, switchIdentity, useIdentity } from "./session";

export function Profile() {
  const { data: user } = useIdentity();
  const cache = useQueryClient();
  const update = useMutation({
    mutationFn: (name: FormDataEntryValue | null) =>
      api("/auth/me", profile, "PATCH", { name }),
    onSuccess: (data) => {
      cache.setQueryData(["identity"], data);
      notify.success("Profile updated");
    },
  });
  if (!user) return null;
  return (
    <div className="max-w-xl grid gap-6">
      <h1 className="text-3xl font-bold tracking-tight">Your profile</h1>
      <Card>
        <div className="flex items-center gap-4 pb-6 border-b mb-6">
          <span className="shrink-0 grid place-items-center bg-blue-500/10 text-accent rounded-full size-14 font-bold text-xl">
            {user.name[0].toUpperCase()}
          </span>
          <div className="wrap-anywhere">
            <h2 className="font-semibold">{user.email}</h2>
            <p className="text-subtle text-sm">
              Member since {new Date(user.created_at).toLocaleDateString()}
            </p>
          </div>
        </div>
        <form
          className="grid gap-5"
          onSubmit={(e) => {
            e.preventDefault();
            update.mutate(new FormData(e.currentTarget).get("name"));
          }}
        >
          <Field
            label="Display name"
            required
            name="name"
            defaultValue={user.name}
            maxLength={80}
            pattern=".*\S.*"
          />
          {update.error && (
            <p role="alert" className="text-danger">
              {update.error.message}
            </p>
          )}
          <Button className="justify-self-start" disabled={update.isPending}>
            Save profile
          </Button>
        </form>
      </Card>
      <Link className="font-medium text-accent flex gap-2" href="/account">
        <ShieldCheck />
        Password and sessions
      </Link>
    </div>
  );
}

const sessions = z.object({
  items: z.array(
    z.object({
      id: z.uuid(),
      device: z.string(),
      created_at: z.string(),
      current: z.boolean(),
    }),
  ),
});
export function Account() {
  const user = useIdentity().data;
  const list = useQuery({
    queryKey: ["private", user?.id, "sessions"],
    queryFn: () => api("/auth/sessions", sessions),
  });
  const revoke = useMutation({
    mutationFn: (id: string) => api("/auth/sessions/" + id, z.null(), "DELETE"),
    onSuccess: () => {
      notify.success("Session revoked");
      void list.refetch();
    },
    onError: (e) => notify.error(e.message),
  });
  const change = useMutation({
    mutationFn: (values: FormData) =>
      api(
        "/auth/change-password",
        z.null(),
        "POST",
        Object.fromEntries(values),
      ),
    onSuccess: () => switchIdentity("/sign-in"),
  });
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    change.mutate(new FormData(e.currentTarget));
  }
  return (
    <div className="max-w-2xl grid gap-6">
      <h1 className="text-3xl font-bold tracking-tight">Account settings</h1>
      <Card>
        <h2 className="font-semibold text-lg">Change password</h2>
        <p className="text-subtle text-sm mt-1 mb-5">
          This signs you out on every device.
        </p>
        <form method="post" className="grid gap-4" onSubmit={submit}>
          <Field
            name="current_password"
            label="Current password"
            type="password"
            required
            autoComplete="current-password"
            maxLength={128}
          />
          <Field
            name="new_password"
            label="New password"
            placeholder="At least 12 characters"
            required
            type="password"
            autoComplete="new-password"
            minLength={12}
            maxLength={128}
          />
          {change.error && (
            <p role="alert" className="text-danger">
              {change.error.message}
            </p>
          )}
          <Button disabled={change.isPending} className="justify-self-start">
            Change password
          </Button>
        </form>
      </Card>
      <Card>
        <h2 className="font-semibold text-lg mb-4">Active sessions</h2>
        {list.isPending ? (
          <Skeleton className="h-24" />
        ) : list.error ? (
          <ErrorState
            message={list.error.message}
            retry={() => void list.refetch()}
          />
        ) : (
          list.data?.items.map((item) => (
            <div
              key={item.id}
              className="flex flex-wrap sm:flex-nowrap gap-4 py-4 border-t items-center"
            >
              <MonitorSmartphone className="text-accent shrink-0" />
              <div className="text-sm grow wrap-anywhere">
                <p>{item.device}</p>
                <p className="text-subtle mt-1">
                  Signed in {new Date(item.created_at).toLocaleString()}
                </p>
              </div>
              {item.current ? (
                <span className="text-accent text-sm whitespace-nowrap font-medium">
                  This device
                </span>
              ) : (
                <Button
                  variant="outline"
                  disabled={revoke.isPending}
                  onClick={() => revoke.mutate(item.id)}
                >
                  Revoke
                </Button>
              )}
            </div>
          ))
        )}
      </Card>
    </div>
  );
}
