"use client";
import { useEffect, type ReactNode } from "react";
import { usePathname, useRouter } from "next/navigation";
import Link from "next/link";
import { useQuery, useQueryClient, useMutation } from "@tanstack/react-query";
import { z } from "zod";
import { LogOut } from "lucide-react";
import { api, ApiError } from "@/lib/api/client";
import { Skeleton } from "@/components/ui/primitives";
import { Button } from "@/components/ui/button";
import { ErrorState, notify } from "@/components/feedback";

export const profile = z.object({
  id: z.uuid(),
  name: z.string(),
  email: z.string(),
  created_at: z.string(),
});
export function useIdentity() {
  return useQuery({
    queryKey: ["identity"],
    queryFn: async () => {
      try {
        return await api("/auth/me", profile);
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) return null;
        throw e;
      }
    },
    refetchInterval: 60000,
    refetchOnWindowFocus: "always",
  });
}

// Force a fresh document and empty query cache on every account transition.
export function switchIdentity(destination: string) {
  localStorage.setItem("datamind-session-event", crypto.randomUUID());
  window.location.replace(destination);
}

export function PrivateContent({ children }: { children: ReactNode }) {
  const session = useIdentity();
  const client = useQueryClient();
  const router = useRouter();
  const path = usePathname();
  const isPublic = path === "/dashboard";
  useEffect(() => {
    const expired = () => {
      client.setQueryData(["identity"], null);
      client.removeQueries({ predicate: (q) => q.queryKey[0] === "private" });
    };
    const changed = (e: StorageEvent) => {
      if (e.key === "datamind-session-event") window.location.reload();
    };
    const restored = (e: PageTransitionEvent) => {
      if (e.persisted) window.location.reload();
    };
    window.addEventListener("datamind:expired", expired);
    window.addEventListener("storage", changed);
    window.addEventListener("pageshow", restored);
    return () => {
      window.removeEventListener("datamind:expired", expired);
      window.removeEventListener("storage", changed);
      window.removeEventListener("pageshow", restored);
    };
  }, [client]);
  useEffect(() => {
    if (!isPublic && session.data === null) router.replace("/sign-in");
  }, [session.data, isPublic, router]);
  if (isPublic) return children;
  if (session.error)
    return (
      <ErrorState
        message={session.error.message}
        retry={() => void session.refetch()}
      />
    );
  if (!session.data) return <Skeleton className="h-52" />;
  return children;
}

export function AccountControl() {
  const session = useIdentity();
  const logout = useMutation({
    mutationFn: () => api("/auth/logout", z.null(), "POST"),
    onSuccess: () => switchIdentity("/sign-in"),
    onError: (e) => notify.error(e.message),
  });
  if (session.isPending) return <Skeleton className="size-9" />;
  if (!session.data)
    return (
      <Button asChild>
        <Link href="/sign-in">Sign in</Link>
      </Button>
    );
  return (
    <div className="flex gap-2 items-center">
      <Link
        href="/profile"
        className="size-9 grid place-items-center rounded-full text-accent bg-blue-500/10 font-bold"
        title={session.data.name}
        aria-label="View profile"
      >
        {session.data.name[0].toUpperCase()}
      </Link>
      <Button
        variant="ghost"
        size="icon"
        aria-label="Sign out"
        title="Sign out"
        disabled={logout.isPending}
        onClick={() => logout.mutate()}
      >
        <LogOut />
      </Button>
    </div>
  );
}
