"use client";

import * as React from "react";
import { ArrowRight, Sparkles } from "lucide-react";

import { BotIllustration } from "@/components/marketing/bot-illustration";
import { Panel } from "./panel";

/**
 * Compact "InvestiBot" assistant panel for the dashboard right column.
 * Greeting + status + disabled chat input. Decorative — no chat backend.
 */
export function InvestiBotPanel({ greeting }: { greeting?: string }) {
  return (
    <Panel className="group relative overflow-hidden p-5 transition-all hover:-translate-y-0.5">
      {/* Ambient gradient sheen */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 opacity-70"
        style={{
          background:
            "radial-gradient(ellipse 80% 60% at 100% 0%, hsl(var(--brand-to) / 0.18), transparent 65%), radial-gradient(ellipse 60% 50% at 0% 100%, hsl(var(--brand-from) / 0.12), transparent 65%)",
        }}
      />
      {/* Top hairline */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-x-5 top-0 h-px"
        style={{
          background:
            "linear-gradient(90deg, transparent, hsl(var(--brand-from) / 0.6), hsl(var(--brand-to) / 0.6), transparent)",
        }}
      />

      <div className="relative z-10 flex items-start gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <Sparkles
              className="h-4 w-4"
              style={{
                color: "hsl(var(--brand-from))",
                filter: "drop-shadow(0 0 6px hsl(var(--brand-from) / 0.7))",
              }}
            />
            <h3 className="font-display text-base font-semibold text-slate-100">
              InvestiBot
            </h3>
          </div>
          <p className="text-[11px] text-slate-500">AI Investment Assistant</p>
          <div className="mt-2 inline-flex items-center gap-1.5 rounded-full border border-emerald-400/30 bg-emerald-400/10 px-2 py-0.5">
            <span className="relative inline-flex h-1.5 w-1.5">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-70" />
              <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-emerald-400 shadow-[0_0_8px_2px_rgba(52,211,153,0.6)]" />
            </span>
            <span className="text-[10px] font-semibold uppercase tracking-wider text-emerald-300">
              Online
            </span>
          </div>
          <p className="mt-3 text-xs leading-relaxed text-slate-300">
            {greeting ??
              "Great to see your portfolio diversified! Midcap funds are performing well."}
          </p>
        </div>
        <div className="relative -mr-1 -mt-1 hidden shrink-0 sm:block">
          {/* Multi-layer glow */}
          <div
            aria-hidden
            className="absolute inset-0 -z-10 rounded-full opacity-80 blur-2xl animate-pulse-soft"
            style={{
              background:
                "radial-gradient(circle, hsl(var(--brand-mid) / 0.55), transparent 60%)",
            }}
          />
          <div
            aria-hidden
            className="absolute inset-2 -z-10 rounded-full opacity-60 blur-xl"
            style={{
              background:
                "radial-gradient(circle, hsl(var(--brand-to) / 0.45), transparent 65%)",
            }}
          />
          <div className="animate-float-y">
            <BotIllustration className="w-[128px]" />
          </div>
        </div>
      </div>

      <div className="relative z-10 mt-4">
        <button
          type="button"
          disabled
          aria-disabled="true"
          title="Coming soon"
          className="flex w-full cursor-not-allowed items-center justify-between gap-2 rounded-xl border border-slate-700/70 bg-slate-900/60 px-3 py-2.5 text-xs text-slate-300 opacity-80 transition-colors hover:border-slate-600"
        >
          <span className="flex items-center gap-2">
            <span
              aria-hidden
              className="inline-flex h-1.5 w-1.5 rounded-full"
              style={{ background: "hsl(var(--brand-from))" }}
            />
            Ask me anything
          </span>
          <ArrowRight className="h-3.5 w-3.5" />
        </button>
      </div>
    </Panel>
  );
}
