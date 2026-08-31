import * as React from "react";

import { CinematicBackdrop } from "./cinematic-backdrop";
import { MarketingHero } from "./marketing-hero";

export function AuthShell({ children }: { children: React.ReactNode }) {
  return (
    <main className="relative min-h-screen w-full overflow-hidden marketing-bg text-slate-100">
      {/* Cinematic SVG backdrop: skyline + chart lines + tickers + orbs */}
      <div aria-hidden className="pointer-events-none absolute inset-0">
        <CinematicBackdrop />
      </div>

      {/* Subtle grid plane over the lower half */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-x-0 bottom-0 top-1/2 grid-pattern opacity-20"
        style={{
          maskImage:
            "linear-gradient(to top, black 30%, transparent 100%)",
          WebkitMaskImage:
            "linear-gradient(to top, black 30%, transparent 100%)",
        }}
      />

      {/* Bottom skyline gradient wash */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-x-0 bottom-0 h-48"
        style={{
          background:
            "linear-gradient(180deg, transparent 0%, hsl(var(--brand-mid) / 0.18) 60%, hsl(var(--brand-to) / 0.22) 100%)",
        }}
      />

      <div
        className="relative z-10 mx-auto flex min-h-screen w-full max-w-[1280px] flex-col items-center justify-center gap-10 px-4 py-10 lg:flex-row lg:items-center lg:justify-between lg:gap-16 lg:px-10"
        style={{ perspective: "1800px" }}
      >
        <div className="flex w-full justify-center lg:w-[440px] lg:shrink-0 lg:justify-start">
          {children}
        </div>
        <MarketingHero />
      </div>
    </main>
  );
}
