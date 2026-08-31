"use client";

import * as React from "react";
import { Bell } from "lucide-react";

import { cn } from "@/lib/utils";

export interface NotificationsBellProps {
  count?: number;
  onClick?: () => void;
  className?: string;
}

export function NotificationsBell({ count = 0, onClick, className }: NotificationsBellProps) {
  const has = count > 0;
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={has ? `${count} notifications` : "Notifications"}
      className={cn(
        "relative inline-flex h-10 w-10 items-center justify-center rounded-xl border border-slate-800/70 bg-slate-900/40 text-slate-300 transition-colors hover:bg-slate-800/60 hover:text-slate-100",
        className,
      )}
    >
      <Bell className="h-4 w-4" />
      {has && (
        <span
          className="absolute -right-1 -top-1 inline-flex h-4 min-w-[16px] items-center justify-center rounded-full px-1 text-[10px] font-semibold text-white"
          style={{
            background:
              "linear-gradient(135deg, hsl(var(--brand-from)), hsl(var(--brand-to)))",
            boxShadow: "0 0 10px hsl(var(--brand-mid) / 0.55)",
          }}
        >
          {count > 9 ? "9+" : count}
        </span>
      )}
    </button>
  );
}
