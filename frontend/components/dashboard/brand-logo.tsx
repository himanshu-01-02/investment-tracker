import * as React from "react";
import { cn } from "@/lib/utils";

/**
 * "Investment Tracker" logo lockup: a gradient line-chart-arrow mark inside
 * a rounded badge with a glowing aura, paired with a stacked wordmark.
 * Single inline-SVG component — clean swap-point for a final commissioned
 * logo later. Used in the sidebar header.
 */
export function BrandLogo({ className }: { className?: string }) {
  return (
    <div className={cn("flex flex-col items-center gap-2 select-none", className)}>
      <svg
        viewBox="0 0 96 96"
        role="img"
        aria-label="Investment Tracker logo"
        className="h-14 w-14"
        xmlns="http://www.w3.org/2000/svg"
      >
        <defs>
          <linearGradient id="brand-stroke" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="hsl(188 95% 55%)" />
            <stop offset="50%" stopColor="hsl(217 91% 60%)" />
            <stop offset="100%" stopColor="hsl(270 91% 65%)" />
          </linearGradient>
          <radialGradient id="brand-glow" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="hsl(217 91% 60%)" stopOpacity="0.55" />
            <stop offset="100%" stopColor="hsl(217 91% 60%)" stopOpacity="0" />
          </radialGradient>
          <filter id="brand-soft" x="-50%" y="-50%" width="200%" height="200%">
            <feGaussianBlur stdDeviation="4" />
          </filter>
        </defs>
        <circle cx="48" cy="48" r="40" fill="url(#brand-glow)" filter="url(#brand-soft)" />
        <rect
          x="14"
          y="14"
          width="68"
          height="68"
          rx="18"
          fill="hsl(220 60% 8%)"
          stroke="url(#brand-stroke)"
          strokeWidth="2"
        />
        <path
          d="M62 32 L72 32 L72 42"
          fill="none"
          stroke="url(#brand-stroke)"
          strokeWidth="3.5"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <path
          d="M24 62 L38 50 L48 56 L72 32"
          fill="none"
          stroke="url(#brand-stroke)"
          strokeWidth="3.5"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <circle cx="38" cy="50" r="2.6" fill="hsl(188 95% 75%)" />
        <circle cx="48" cy="56" r="2.6" fill="hsl(270 91% 80%)" />
      </svg>

      <div className="text-center leading-tight">
        <p className="font-display text-[15px] font-bold tracking-[0.18em] text-slate-100">
          INVESTMENT
        </p>
        <p className="font-display text-[15px] font-bold tracking-[0.18em]">
          <span className="gradient-text">TRACKER</span>
        </p>
        <p className="mt-1 text-[9px] font-semibold uppercase tracking-[0.3em] text-slate-500">
          Track · Analyze · Grow
        </p>
      </div>
    </div>
  );
}
