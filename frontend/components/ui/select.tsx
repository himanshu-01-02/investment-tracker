"use client";

import * as React from "react";
import { cn } from "@/lib/utils";

export const Select = React.forwardRef<
  HTMLSelectElement,
  React.SelectHTMLAttributes<HTMLSelectElement>
>(({ className, children, ...props }, ref) => (
  <select
    ref={ref}
    className={cn(
      "flex h-10 w-full rounded-xl border border-slate-700/70 bg-slate-900/50 px-3 py-2 text-sm text-slate-100",
      "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[hsl(var(--brand-from))]",
      "disabled:cursor-not-allowed disabled:opacity-50",
      "[&>option]:bg-slate-900 [&>option]:text-slate-100",
      className,
    )}
    {...props}
  >
    {children}
  </select>
));
Select.displayName = "Select";
