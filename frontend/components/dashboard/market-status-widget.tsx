"use client";

import * as React from "react";

/**
 * Decorative client-side market status widget.
 * Computes whether NSE is open (Mon–Fri 09:15–15:30 IST) and shows a live
 * countdown to the next open/close. Pure UI — no API calls.
 */

const IST_OFFSET_MIN = 330; // +05:30
const OPEN_HOUR = 9;
const OPEN_MIN = 15;
const CLOSE_HOUR = 15;
const CLOSE_MIN = 30;

function nowInIST(): Date {
  const now = new Date();
  const utcMs = now.getTime() + now.getTimezoneOffset() * 60000;
  return new Date(utcMs + IST_OFFSET_MIN * 60000);
}

function pad(n: number) {
  return n.toString().padStart(2, "0");
}

function diffHMS(target: Date, ref: Date): string {
  const ms = Math.max(0, target.getTime() - ref.getTime());
  const total = Math.floor(ms / 1000);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  return `${pad(h)}:${pad(m)}:${pad(s)}`;
}

function nextOpenClose(ist: Date): { open: boolean; until: Date } {
  const day = ist.getDay(); // 0 = Sun, 6 = Sat
  const open = new Date(ist);
  open.setHours(OPEN_HOUR, OPEN_MIN, 0, 0);
  const close = new Date(ist);
  close.setHours(CLOSE_HOUR, CLOSE_MIN, 0, 0);
  const isWeekday = day >= 1 && day <= 5;
  if (isWeekday && ist >= open && ist < close) {
    return { open: true, until: close };
  }
  // Next open: tomorrow's open if before today's open & weekday, else find next weekday
  const target = new Date(ist);
  target.setHours(OPEN_HOUR, OPEN_MIN, 0, 0);
  if (isWeekday && ist < open) {
    return { open: false, until: target };
  }
  // Advance day by day until weekday
  do {
    target.setDate(target.getDate() + 1);
  } while (target.getDay() === 0 || target.getDay() === 6);
  return { open: false, until: target };
}

export function MarketStatusWidget() {
  const [tick, setTick] = React.useState(0);
  React.useEffect(() => {
    const id = setInterval(() => setTick((t) => t + 1), 1000);
    return () => clearInterval(id);
  }, []);
  // tick is consumed by the render below; declare to silence unused-var
  void tick;

  const ist = nowInIST();
  const { open, until } = nextOpenClose(ist);
  const label = open ? "Market is Open" : "Market is Closed";
  const sub = open
    ? `Closes in ${diffHMS(until, ist)}`
    : `Opens in ${diffHMS(until, ist)}`;
  const dotColor = open ? "bg-emerald-400" : "bg-rose-400";
  const dotGlow = open ? "shadow-[0_0_10px_2px_rgba(52,211,153,0.6)]" : "shadow-[0_0_10px_2px_rgba(251,113,133,0.45)]";

  return (
    <div className="rounded-xl border border-slate-800/80 bg-slate-900/40 p-3 backdrop-blur-sm">
      <div className="flex items-center gap-2">
        <span className={`h-2 w-2 rounded-full ${dotColor} ${dotGlow}`} />
        <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-200">
          {label}
        </span>
      </div>
      <p className="mt-1 text-[10px] text-slate-400">{sub}</p>
      {/* Decorative mini sparkline */}
      <svg viewBox="0 0 120 36" className="mt-2 h-9 w-full" aria-hidden>
        <defs>
          <linearGradient id="ms-spark" x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="hsl(188 95% 55%)" />
            <stop offset="100%" stopColor="hsl(270 91% 65%)" />
          </linearGradient>
          <linearGradient id="ms-fill" x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stopColor="hsl(217 91% 60%)" stopOpacity="0.35" />
            <stop offset="100%" stopColor="hsl(217 91% 60%)" stopOpacity="0" />
          </linearGradient>
        </defs>
        <path
          d="M0 28 L15 22 L30 26 L45 18 L60 22 L75 12 L90 16 L105 8 L120 12 L120 36 L0 36 Z"
          fill="url(#ms-fill)"
        />
        <path
          d="M0 28 L15 22 L30 26 L45 18 L60 22 L75 12 L90 16 L105 8 L120 12"
          fill="none"
          stroke="url(#ms-spark)"
          strokeWidth="1.5"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    </div>
  );
}
