"use client";
import { Dialog } from "radix-ui";
import { X } from "lucide-react";
import type { ReactNode } from "react";
import { Button } from "./button";

export function Modal({
  trigger,
  title,
  description,
  children,
  drawer = false,
  open,
  onOpenChange,
}: {
  trigger: ReactNode;
  title: string;
  description: string;
  children: ReactNode;
  drawer?: boolean;
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
}) {
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Trigger asChild>{trigger}</Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-black/40" />
        <Dialog.Content
          className={
            "fixed z-50 bg-card p-6 shadow-xl overflow-auto " +
            (drawer
              ? "inset-y-0 left-0 w-72"
              : "left-1/2 top-1/2 -translate-1/2 rounded-2xl w-[min(92vw,420px)] max-h-[90vh]")
          }
        >
          <Dialog.Title className="text-lg font-bold pr-8">
            {title}
          </Dialog.Title>
          <Dialog.Description className="mt-2 mb-6 text-sm text-subtle">
            {description}
          </Dialog.Description>
          {children}
          <Dialog.Close asChild>
            <Button
              size="icon"
              variant="ghost"
              className="absolute right-3 top-3"
              aria-label="Close"
            >
              <X />
            </Button>
          </Dialog.Close>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
