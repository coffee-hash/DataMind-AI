import { Slot } from "radix-ui";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";
import type { ComponentProps } from "react";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2.5 rounded-[10px] font-semibold text-sm whitespace-nowrap cursor-pointer transition disabled:opacity-50 disabled:pointer-events-none [&_svg]:size-[18px]",
  {
    variants: {
      variant: {
        default:
          "bg-primary text-white shadow-[0_4px_10px_#315dfa25] hover:brightness-110",
        outline: "bg-card border border-border hover:bg-muted",
        ghost: "hover:bg-muted",
      },
      size: {
        default: "h-10 px-4",
        lg: "h-[52px] px-6 text-[15px]",
        icon: "size-10",
      },
    },
    defaultVariants: { variant: "default", size: "default" },
  },
);
function Button({
  asChild,
  variant,
  size,
  className,
  ...props
}: ComponentProps<"button"> &
  VariantProps<typeof buttonVariants> & { asChild?: boolean }) {
  const Comp = asChild ? Slot.Root : "button";
  return (
    <Comp
      className={cn(buttonVariants({ variant, size }), className)}
      {...props}
    />
  );
}
export { Button, buttonVariants };
