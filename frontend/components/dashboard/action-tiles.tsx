"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowRight, FileText, PieChart, ArrowLeftRight, Target } from "lucide-react";
import type { LucideIcon } from "lucide-react";

import { cn } from "@/lib/utils";

interface ActionTile {
  href: string;
  label: string;
  description: string;
  icon: LucideIcon;
}

const TILES: ActionTile[] = [
  {
    href: "/dashboard/holdings",
    label: "Holdings",
    description: "View your all holdings",
    icon: PieChart,
  },
  {
    href: "/dashboard/transactions",
    label: "Transactions",
    description: "Track all your transactions",
    icon: ArrowLeftRight,
  },
  {
    href: "/dashboard/goals",
    label: "Goals",
    description: "Track your financial goals",
    icon: Target,
  },
  {
    href: "/dashboard/tax",
    label: "Tax Reports",
    description: "Download tax reports",
    icon: FileText,
  },
];

export function ActionTiles({ className }: { className?: string }) {
  return (
    <div className={cn("grid gap-3 sm:grid-cols-2 lg:grid-cols-4", className)}>
      {TILES.map((t) => (
        <Link
          key={t.href}
          href={t.href}
          className="group gradient-border relative overflow-hidden rounded-2xl border border-slate-800/70 bg-slate-900/40 p-4 backdrop-blur-md transition-all duration-200 hover:-translate-y-0.5 hover:bg-slate-900/70 hover:shadow-[0_8px_28px_-12px_hsl(var(--brand-mid)/0.55)]"
        >
          {/* Hover sheen */}
          <div
            aria-hidden
            className="pointer-events-none absolute inset-0 opacity-0 transition-opacity duration-300 group-hover:opacity-100"
            style={{
              background:
                "radial-gradient(ellipse 100% 80% at 0% 0%, hsl(var(--brand-from) / 0.12), transparent 60%)",
            }}
          />
          <div className="relative z-10 flex items-center gap-3">
            <span
              aria-hidden
              className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-slate-700/60 transition-all group-hover:scale-105"
              style={{
                background:
                  "linear-gradient(135deg, hsl(var(--brand-from) / 0.22), hsl(var(--brand-to) / 0.22))",
                boxShadow:
                  "inset 0 1px 0 hsl(255 100% 100% / 0.06), 0 0 16px -4px hsl(var(--brand-mid) / 0.45)",
              }}
            >
              <t.icon
                className="h-4.5 w-4.5"
                style={{
                  color: "hsl(var(--brand-from))",
                  filter: "drop-shadow(0 0 6px hsl(var(--brand-from) / 0.65))",
                }}
              />
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-sm font-semibold text-slate-100">{t.label}</p>
              <p className="text-[11px] text-slate-400">{t.description}</p>
            </div>
            <ArrowRight className="h-4 w-4 shrink-0 text-slate-500 transition-all group-hover:translate-x-0.5 group-hover:text-[hsl(var(--brand-from))]" />
          </div>
        </Link>
      ))}
    </div>
  );
}
