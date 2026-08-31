"use client";

import * as React from "react";
import { Moon, Sun } from "lucide-react";

import { cn } from "@/lib/utils";

/**
 * Decorative dark-mode toggle pill. The app is dark-only today; this is a
 * cosmetic match to the mockup. Stores its visual state locally so the
 * pill animates on click, but does not change theme.
 */
export function DarkModeToggle() {
  const [on, setOn] = React.useState(true);
  return (
    <button
      type="button"
      onClick={() => setOn((v) => !v)}
      role="switch"
      aria-checked={on}
      className={cn(
        "flex w-full items-center gap-3 rounded-xl border border-slate-800/80 bg-slate-900/40 px-3 py-2 text-left",
        "transition-colors hover:bg-slate-900/60",
      )}
    >
      <span className="inline-flex h-7 w-7 items-center justify-center rounded-md bg-slate-800/70 text-slate-200">
        {on ? <Moon className="h-3.5 w-3.5" /> : <Sun className="h-3.5 w-3.5" />}
      </span>
      <span className="flex-1 text-xs font-medium text-slate-200">Dark Mode</span>
      <span
        className={cn(
          "relative inline-flex h-5 w-9 items-center rounded-full transition-colors",
          on ? "bg-gradient-brand" : "bg-slate-700",
        )}
        style={
          on
            ? {
                background:
                  "linear-gradient(90deg, hsl(var(--brand-from)), hsl(var(--brand-to)))",
              }
            : undefined
        }
      >
        <span
          className={cn(
            "inline-block h-4 w-4 transform rounded-full bg-white shadow transition-transform",
            on ? "translate-x-4" : "translate-x-1",
          )}
        />
      </span>
    </button>
  );
}
