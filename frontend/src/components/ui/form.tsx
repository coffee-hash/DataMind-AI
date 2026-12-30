"use client";
import { useId, type ComponentProps } from "react";
import { FormProvider } from "react-hook-form";
export const Form = FormProvider;
export function Field({
  label,
  error,
  ...props
}: Omit<ComponentProps<"input">, "id"> & { label: string; error?: string }) {
  const id = useId();
  return (
    <div className="grid gap-2 text-sm">
      <label htmlFor={id} className="font-medium">
        {label}
      </label>
      <input
        {...props}
        id={id}
        aria-invalid={!!error}
        aria-describedby={error ? id + "-error" : undefined}
        className="border rounded-lg p-3 bg-background"
      />
      {error && (
        <span role="alert" id={id + "-error"} className="text-danger">
          {error}
        </span>
      )}
    </div>
  );
}
