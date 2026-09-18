import type { SelectHTMLAttributes } from "react";

export function Select({ className = "", children, ...props }: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      className={`rounded-md border border-border bg-surface px-2 py-1 text-sm text-fg focus:border-accent focus:outline-none disabled:opacity-50 ${className}`}
      {...props}
    >
      {children}
    </select>
  );
}
