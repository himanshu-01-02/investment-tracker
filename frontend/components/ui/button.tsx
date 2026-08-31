"use client";

import * as React from "react";
import { cn } from "@/lib/utils";

export const Button = React.forwardRef<
  HTMLButtonElement,
  React.ButtonHTMLAttributes<HTMLButtonElement> & {
    variant?: "default" | "outline" | "ghost";
  }
>(({ className, variant = "default", ...props }, ref) => {
  const base =
    "inline-flex items-center justify-center rounded-xl px-4 py-2 text-sm font-medium " +
    "transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[hsl(var(--brand-from))] " +
    "disabled:pointer-events-none disabled:opacity-50";
  const variants: Record<string, string> = {
    default:
      "text-white shadow-[0_8px_24px_-8px_hsl(var(--brand-mid)/0.55)] [background:linear-gradient(90deg,hsl(var(--brand-from)),hsl(var(--brand-mid))_50%,hsl(var(--brand-to)))] hover:brightness-110",
    outline:
      "border border-slate-700/70 bg-slate-900/40 text-slate-200 hover:bg-slate-800/60 hover:text-slate-100",
    ghost: "text-slate-300 hover:bg-slate-800/50 hover:text-slate-100",
  };
  return <button ref={ref} className={cn(base, variants[variant], className)} {...props} />;
});
Button.displayName = "Button";
