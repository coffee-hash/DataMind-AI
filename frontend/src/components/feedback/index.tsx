"use client";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
export const notify = toast;
export function ErrorState({
  message,
  retry,
}: {
  message: string;
  retry: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center gap-3 text-sm text-danger"
    >
      <span className="break-all">{message}</span>
      <Button variant="outline" onClick={retry}>
        Retry
      </Button>
    </div>
  );
}
