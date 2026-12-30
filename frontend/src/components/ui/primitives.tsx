import type { ComponentProps, ReactNode } from "react";
import { cn } from "@/lib/utils";

export function Card({ className, ...props }: ComponentProps<"div">) {
  return (
    <div
      className={cn(
        "rounded-2xl border bg-card p-6 shadow-[0_3px_12px_#27467605]",
        className,
      )}
      {...props}
    />
  );
}
export function Table(props: ComponentProps<"table">) {
  return (
    <div className="overflow-x-auto">
      <table
        className="w-full text-left text-sm [&_th]:p-4 [&_td]:p-4 [&_th]:text-subtle [&_tr]:border-b"
        {...props}
      />
    </div>
  );
}
export function Skeleton({ className, ...props }: ComponentProps<"div">) {
  return (
    <div
      aria-hidden
      className={cn("animate-pulse rounded-lg bg-muted", className)}
      {...props}
    />
  );
}
export function EmptyState({
  title,
  children,
  icon,
}: {
  title: string;
  children: ReactNode;
  icon: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center text-center gap-3 py-8">
      {icon}
      <h2 className="font-semibold text-lg">{title}</h2>
      <div className="text-sm text-subtle max-w-sm">{children}</div>
    </div>
  );
}
