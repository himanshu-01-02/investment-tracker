"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { GlobalLoader } from "@/components/ui/global-loader";
import { DashboardSidebar } from "@/components/dashboard/dashboard-sidebar";
import { DashboardTopbar } from "@/components/dashboard/dashboard-topbar";
import { TickerBar } from "@/components/dashboard/ticker-bar";
import { resolveTitle } from "@/components/dashboard/route-title";
import { api, ApiError, type RemindersResponse } from "@/lib/api";
import { useAuthGuard, logout } from "@/lib/auth";
import { PrivacyProvider } from "@/lib/privacy";

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return (
    <PrivacyProvider>
      <DashboardLayoutInner>{children}</DashboardLayoutInner>
    </PrivacyProvider>
  );
}

function DashboardLayoutInner({ children }: { children: React.ReactNode }) {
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

  const overdueCount = reminders?.overdue.length ?? 0;
  const title = resolveTitle(pathname);

  return (
    <div className="relative flex min-h-screen marketing-bg text-slate-100">
      {/* Decorative grid plane behind everything */}
      <div
        aria-hidden
        className="pointer-events-none fixed inset-0 grid-pattern opacity-15"
        style={{
          maskImage:
            "radial-gradient(ellipse at center, black 30%, transparent 80%)",
          WebkitMaskImage:
            "radial-gradient(ellipse at center, black 30%, transparent 80%)",
        }}
      />

      <DashboardSidebar />

      <div className="relative z-10 flex min-h-screen min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 border-b border-slate-800/70 bg-slate-950/70 backdrop-blur-xl">
          <div className="flex items-center gap-2 px-6 pt-4">
            <div className="flex-1">
              <DashboardTopbar
                title={title}
                email={user?.email}
                reminderCount={overdueCount}
                onSignOut={() => logout(router)}
              />
            </div>
          </div>
          <div className="px-6 pb-4">
            <TickerBar />
          </div>
        </header>

        <main className="flex-1 px-6 py-6">
          <div className="mx-auto w-full max-w-7xl space-y-5">
            {error && (
              <p className="rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-sm text-red-300">
                {error}
              </p>
            )}
            {reminders && reminders.overdue.length > 0 && pathname !== "/dashboard/imports" && (
              <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-sm">
                <span className="font-medium text-amber-200">
                  {reminders.overdue.length} account
                  {reminders.overdue.length === 1 ? "" : "s"} need a fresh import
                </span>{" "}
                <span className="text-amber-200/80">
                  ({reminders.overdue.map((o) => o.name).join(", ")}).
                </span>{" "}
                <Link href="/dashboard/imports" className="font-medium text-amber-100 underline">
                  Upload statements →
                </Link>
              </div>
            )}
            {children}
          </div>
        </main>
      </div>
      <GlobalLoader />
    </div>
  );
}
