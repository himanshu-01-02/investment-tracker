"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  ArrowDownUp,
  Bot,
  Coins,
  FileText,
  LayoutDashboard,
  ListChecks,
  PiggyBank,
  Receipt,
  Sparkles,
  Target,
  Upload,
  Wallet,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

import { BrandLogo } from "./brand-logo";
import { DarkModeToggle } from "./dark-mode-toggle";
import { MarketStatusWidget } from "./market-status-widget";

interface NavItem {
  href: string;
  label: string;
  icon: LucideIcon;
}

const NAV: NavItem[] = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/dashboard/holdings", label: "Holdings", icon: Wallet },
  { href: "/dashboard/accounts", label: "Accounts", icon: ListChecks },
  { href: "/dashboard/assets", label: "Assets", icon: Sparkles },
  { href: "/dashboard/transactions", label: "Transactions", icon: ArrowDownUp },
  { href: "/dashboard/imports", label: "Imports", icon: Upload },
  { href: "/dashboard/ppf", label: "PPF", icon: PiggyBank },
  { href: "/dashboard/gold", label: "Gold", icon: Coins },
  { href: "/dashboard/goals", label: "Goals", icon: Target },
  { href: "/dashboard/tax", label: "Tax", icon: Receipt },
  { href: "/dashboard/advisor", label: "Advisor", icon: Bot },
];

void FileText; // reserved for future use

export function DashboardSidebar() {
  const pathname = usePathname();
  return (
    <aside className="hidden h-screen w-[240px] shrink-0 flex-col border-r border-slate-800/70 bg-slate-950/60 backdrop-blur-xl lg:sticky lg:top-0 lg:flex">
      <div className="flex flex-col items-center px-4 py-6">
        <BrandLogo />
      </div>
      <nav className="flex-1 overflow-y-auto px-3 pb-4">
        <ul className="space-y-1">
          {NAV.map((n) => {
            const active =
              pathname === n.href ||
              (n.href !== "/dashboard" && pathname.startsWith(`${n.href}/`));
            const Icon = n.icon;
            return (
              <li key={n.href}>
                <Link
                  href={n.href}
                  className={
                    "group relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm transition-all duration-200 " +
                    (active
                      ? "text-white"
                      : "text-slate-400 hover:bg-slate-800/40 hover:text-slate-100 hover:translate-x-0.5")
                  }
                  style={
                    active
                      ? {
                          background:
                            "linear-gradient(90deg, hsl(var(--brand-from) / 0.22), hsl(var(--brand-to) / 0.18) 60%, transparent)",
                          boxShadow:
                            "inset 0 0 0 1px hsl(var(--brand-from) / 0.35), 0 0 24px -8px hsl(var(--brand-from) / 0.5)",
                        }
                      : undefined
                  }
                >
                  {/* Left accent bar */}
                  {active && (
                    <span
                      aria-hidden
                      className="absolute left-0 top-1/2 h-6 w-0.5 -translate-y-1/2 rounded-full"
                      style={{
                        background:
                          "linear-gradient(180deg, hsl(var(--brand-from)), hsl(var(--brand-to)))",
                        boxShadow:
                          "0 0 10px hsl(var(--brand-from) / 0.8)",
                      }}
                    />
                  )}
                  <Icon
                    className="h-4 w-4 shrink-0"
                    style={
                      active
                        ? {
                            color: "hsl(var(--brand-from))",
                            filter:
                              "drop-shadow(0 0 6px hsl(var(--brand-from) / 0.7))",
                          }
                        : undefined
                    }
                  />
                  <span className="font-medium">{n.label}</span>
                  {active && (
                    <span
                      aria-hidden
                      className="absolute right-3 h-1.5 w-1.5 rounded-full"
                      style={{
                        background: "hsl(var(--brand-from))",
                        boxShadow: "0 0 8px hsl(var(--brand-from))",
                      }}
                    />
                  )}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
      <div className="space-y-3 border-t border-slate-800/70 px-3 py-3">
        <MarketStatusWidget />
        <DarkModeToggle />
      </div>
    </aside>
  );
}
