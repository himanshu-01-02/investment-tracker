"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { api, ApiError, type RemindersResponse } from "@/lib/api";
import { useAuthGuard, logout } from "@/lib/auth";

const NAV = [
  { href: "/dashboard", label: "Dashboard" },
  { href: "/dashboard/holdings", label: "Holdings" },
  { href: "/dashboard/accounts", label: "Accounts" },
  { href: "/dashboard/assets", label: "Assets" },
  { href: "/dashboard/transactions", label: "Transactions" },
  { href: "/dashboard/imports", label: "Imports" },
  { href: "/dashboard/ppf", label: "PPF" },
  { href: "/dashboard/gold", label: "Gold" },
  { href: "/dashboard/goals", label: "Goals" },
  { href: "/dashboard/tax", label: "Tax" },
];

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const { user, error } = useAuthGuard();
  const [reminders, setReminders] = useState<RemindersResponse | null>(null);

  useEffect(() => {
    if (!user) return;
    api
      .reminders()
      .then(setReminders)
      .catch((err) => {
        if (!(err instanceof ApiError)) return;
      });
  }, [user, pathname]);

  return (
    <div className="min-h-screen flex flex-col">
      <header className="border-b border-border bg-card">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-3">
          <Link href="/dashboard" className="text-lg font-semibold">
            Investment Tracker
          </Link>
          <div className="flex items-center gap-3">
            {user && <span className="text-sm text-muted-foreground">{user.email}</span>}
            <Button variant="outline" onClick={() => logout(router)}>
              Sign out
            </Button>
          </div>
        </div>
        <nav className="mx-auto max-w-7xl px-6 pb-2 flex flex-wrap gap-1">
          {NAV.map((n) => {
            const active = pathname === n.href;
            return (
              <Link
                key={n.href}
                href={n.href}
                className={
                  "rounded-md px-3 py-1.5 text-sm transition-colors " +
                  (active
                    ? "bg-primary text-primary-foreground"
                    : "text-muted-foreground hover:bg-muted hover:text-foreground")
                }
              >
                {n.label}
              </Link>
            );
          })}
        </nav>
      </header>
      <main className="mx-auto w-full max-w-7xl flex-1 p-6 space-y-6">
        {error && <p className="text-sm text-destructive">{error}</p>}
        {reminders && reminders.overdue.length > 0 && pathname !== "/dashboard/imports" && (
          <div className="rounded-md border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-sm">
            <span className="font-medium">
              {reminders.overdue.length} account
              {reminders.overdue.length === 1 ? "" : "s"} need a fresh import
            </span>{" "}
            <span className="text-muted-foreground">
              ({reminders.overdue.map((o) => o.name).join(", ")}).
            </span>{" "}
            <Link href="/dashboard/imports" className="underline">
              Upload statements →
            </Link>
          </div>
        )}
        {children}
      </main>
    </div>
  );
}
