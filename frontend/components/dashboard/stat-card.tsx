"use client";

import * as React from "react";

import { cn } from "@/lib/utils";

/**
 * Build a deterministic pseudo-sparkline path from a numeric seed. Same
 * input always produces the same line, so cards stay stable across renders
 * but each card looks distinct.
 */
function buildPath(seed: number, points = 18, w = 200, h = 48): string {
  let s = Math.floor(Math.abs(seed)) || 1;
  const rnd = () => {
    s = (s * 9301 + 49297) % 233280;
    return s / 233280;
  };
  const ys: number[] = [];
  let prev = 0.5;
  for (let i = 0; i < points; i++) {
    const drift = (rnd() - 0.5) * 0.4;
    prev = Math.max(0.1, Math.min(0.9, prev + drift));
    ys.push(prev);
  }
  const dx = w / (points - 1);
  return ys
    .map((y, i) => `${i === 0 ? "M" : "L"}${(i * dx).toFixed(2)} ${(h * (1 - y)).toFixed(2)}`)
    .join(" ");
}

export interface StatCardProps {
  label: string;
  value: string;
  delta?: string;
  sub?: string;
  seed?: number;
  tone?: "positive" | "negative" | "neutral";
  className?: string;
}

export function StatCard({
  label,
  value,
  delta,
  sub,
  seed = 1,
  tone,
  className,
}: StatCardProps) {
  let resolvedTone: "positive" | "negative" | "neutral" = tone ?? "neutral";
  if (!tone && delta) {
    const numeric = parseFloat(delta.replace(/[^\d.\-]/g, ""));
    if (!Number.isNaN(numeric)) {
      resolvedTone = numeric > 0 ? "positive" : numeric < 0 ? "negative" : "neutral";
    }
  }

  const stroke =
    resolvedTone === "positive"
      ? "hsl(155 80% 60%)"
      : resolvedTone === "negative"
        ? "hsl(350 90% 70%)"
        : "hsl(188 95% 60%)";
  const fillFrom =
    resolvedTone === "positive"
      ? "hsl(155 80% 55% / 0.35)"
      : resolvedTone === "negative"
        ? "hsl(350 85% 65% / 0.35)"
        : "hsl(188 95% 55% / 0.35)";
  const accent =
    resolvedTone === "positive"
      ? "hsl(155 80% 55%)"
      : resolvedTone === "negative"
        ? "hsl(350 85% 65%)"
        : "hsl(217 91% 60%)";

  const path = buildPath(seed);
  const areaPath = `${path} L200 48 L0 48 Z`;
  const id = `spark-${Math.abs(seed)}-${resolvedTone}`;

  return (
    <div
      className={cn(
        "group relative overflow-hidden rounded-2xl border border-slate-800/70 bg-slate-900/40 p-4 backdrop-blur-md transition-all",
        "hover:-translate-y-0.5 hover:border-slate-700",
        className,
      )}
      style={{
        boxShadow:
          "inset 0 1px 0 hsl(255 100% 100% / 0.04), 0 1px 0 hsl(0 0% 0% / 0.4)",
      }}
    >
      {/* Corner accent glow */}
      <div
        aria-hidden
        className="pointer-events-none absolute -right-12 -top-12 h-32 w-32 rounded-full opacity-50 blur-2xl transition-opacity group-hover:opacity-80"
        style={{ background: `radial-gradient(circle, ${accent} 0%, transparent 70%)` }}
      />
      {/* Gradient hairline at top */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-x-4 top-0 h-px opacity-60"
        style={{
          background: `linear-gradient(90deg, transparent, ${accent} 50%, transparent)`,
        }}
      />

      <div className="relative z-10 flex flex-col gap-1.5">
        <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-400">
          {label}
        </p>
        <p className="font-display text-[1.4rem] font-semibold leading-tight text-slate-50">
          {value}
        </p>
        {delta && (
          <p
            className={cn(
              "inline-flex items-center gap-1 text-[11px] font-medium tabular-nums",
              resolvedTone === "positive" && "text-emerald-300",
              resolvedTone === "negative" && "text-rose-300",
              resolvedTone === "neutral" && "text-slate-400",
            )}
          >
            <span
              aria-hidden
              className="inline-block"
              style={{ filter: `drop-shadow(0 0 4px ${accent})` }}
            >
              {resolvedTone === "positive" ? "▲" : resolvedTone === "negative" ? "▼" : "•"}
            </span>
            {delta}
          </p>
        )}
        {sub && (
          <p className="line-clamp-2 text-[10px] leading-snug text-slate-500">{sub}</p>
        )}
      </div>

      <svg
        viewBox="0 0 200 48"
        preserveAspectRatio="none"
        className="relative z-10 mt-2 h-12 w-full"
        aria-hidden
      >
        <defs>
          <linearGradient id={`${id}-fill`} x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stopColor={fillFrom} />
            <stop offset="100%" stopColor={fillFrom.replace("0.35", "0")} />
          </linearGradient>
          <filter id={`${id}-glow`} x="-20%" y="-50%" width="140%" height="200%">
            <feGaussianBlur stdDeviation="1.6" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>
        <path d={areaPath} fill={`url(#${id}-fill)`} />
        <path
          d={path}
          fill="none"
          stroke={stroke}
          strokeWidth="1.6"
          strokeLinecap="round"
          strokeLinejoin="round"
          filter={`url(#${id}-glow)`}
        />
      </svg>
    </div>
  );
}
