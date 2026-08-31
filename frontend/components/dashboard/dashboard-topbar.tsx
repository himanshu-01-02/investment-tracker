"use client";

import * as React from "react";
import { ChevronDown, Eye, EyeOff } from "lucide-react";

import { Button } from "@/components/ui/button";
import { usePrivacy } from "@/lib/privacy";
import { NotificationsBell } from "./notifications-bell";

export interface DashboardTopbarProps {
  title: string;
  email?: string;
  reminderCount?: number;
  onSignOut: () => void;
}

function PrivacyToggle() {
  const { hidden, toggle } = usePrivacy();
  return (
    <Button
      variant="ghost"
      onClick={toggle}
      aria-label={hidden ? "Show amounts" : "Hide amounts"}
      title={hidden ? "Show amounts" : "Hide amounts"}
      className="h-10 w-10 rounded-xl border border-slate-800/70 bg-slate-900/40 p-0 text-slate-300 hover:bg-slate-800/60"
    >
      {hidden ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
    </Button>
  );
}

export function DashboardTopbar({
  title,
  email,
  reminderCount = 0,
  onSignOut,
}: DashboardTopbarProps) {
  return (
    <div className="flex items-center justify-between gap-4 px-6 py-4">
      <h1 className="font-display text-xl font-semibold tracking-tight text-slate-100">
        {title}
      </h1>
      <div className="flex items-center gap-3">
        {email && (
          <button
            type="button"
            className="hidden items-center gap-2 rounded-xl border border-slate-800/70 bg-slate-900/40 px-3 py-2 text-xs text-slate-200 backdrop-blur-sm hover:bg-slate-800/60 sm:inline-flex"
          >
            <span className="max-w-[180px] truncate">{email}</span>
            <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
          </button>
        )}
        <PrivacyToggle />
        <NotificationsBell count={reminderCount} />
        <Button variant="outline" onClick={onSignOut}>
          Sign out
        </Button>
      </div>
    </div>
  );
}
