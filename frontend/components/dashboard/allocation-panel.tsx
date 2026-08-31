"use client";

import * as React from "react";
import { Cell, Pie, PieChart, ResponsiveContainer } from "recharts";

import type { AllocationResponse } from "@/lib/api";
import { maskValue, usePrivacy } from "@/lib/privacy";
import { Panel, PanelContent, PanelHeader, PanelTitle, PanelDescription } from "./panel";

// Pairs of [start, end] HSL colors so each slice has its own gradient.
const SLICE_GRADIENTS: [string, string][] = [
  ["hsl(217 91% 65%)", "hsl(217 91% 50%)"], // blue
  ["hsl(270 91% 70%)", "hsl(270 91% 55%)"], // violet
  ["hsl(188 95% 60%)", "hsl(188 95% 45%)"], // cyan
  ["hsl(48 96% 65%)", "hsl(48 96% 50%)"], // amber
  ["hsl(160 80% 60%)", "hsl(160 80% 45%)"], // emerald
  ["hsl(330 85% 70%)", "hsl(330 85% 55%)"], // pink
  ["hsl(20 90% 65%)", "hsl(20 90% 50%)"], // orange
];

function inr(v: number): string {
  return "₹" + v.toLocaleString("en-IN", { maximumFractionDigits: 2 });
}

export function AllocationPanel({
  alloc,
}: {
  alloc: AllocationResponse | null;
}) {
  const { hidden } = usePrivacy();
  const total = alloc ? Number(alloc.total_inr) : 0;

  const data =
    alloc?.buckets.map((b, i) => {
      const [from, to] = SLICE_GRADIENTS[i % SLICE_GRADIENTS.length];
      return {
        key: b.key,
        label: b.label,
        value: Number(b.value_inr),
        from,
        to,
        gradientId: `alloc-grad-${i}`,
      };
    }) ?? [];

  return (
    <Panel>
      <PanelHeader>
        <div>
          <PanelTitle>Allocation by asset class</PanelTitle>
          <PanelDescription>
            Portfolio weights from latest market values.
          </PanelDescription>
        </div>
      </PanelHeader>
      <PanelContent>
        {alloc === null && <p className="text-sm text-slate-400">Loading…</p>}
        {alloc && data.length === 0 && (
          <p className="text-sm text-slate-400">
            No allocation data yet. Add transactions and refresh prices.
          </p>
        )}
        {alloc && data.length > 0 && (
          <div className="grid gap-6 lg:grid-cols-[280px_1fr] lg:items-center">
            <div className="relative mx-auto h-[260px] w-[260px]">
              {/* Outer neon halo */}
              <div
                aria-hidden
                className="absolute inset-2 rounded-full opacity-70 blur-2xl"
                style={{
                  background:
                    "conic-gradient(from 0deg, hsl(188 95% 55% / 0.35), hsl(270 91% 65% / 0.35), hsl(217 91% 60% / 0.35), hsl(188 95% 55% / 0.35))",
                }}
              />
              {/* Soft dark backplate so slices pop */}
              <div
                aria-hidden
                className="absolute inset-6 rounded-full bg-slate-950/60"
              />
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <defs>
                    {data.map((d) => (
                      <linearGradient
                        key={d.gradientId}
                        id={d.gradientId}
                        x1="0%"
                        y1="0%"
                        x2="100%"
                        y2="100%"
                      >
                        <stop offset="0%" stopColor={d.from} />
                        <stop offset="100%" stopColor={d.to} />
                      </linearGradient>
                    ))}
                  </defs>
                  <Pie
                    data={data}
                    dataKey="value"
                    cx="50%"
                    cy="50%"
                    innerRadius={78}
                    outerRadius={118}
                    paddingAngle={3}
                    stroke="hsl(222 35% 8%)"
                    strokeWidth={2}
                  >
                    {data.map((d) => (
                      <Cell key={d.key} fill={`url(#${d.gradientId})`} />
                    ))}
                  </Pie>
                </PieChart>
              </ResponsiveContainer>
              {/* Inner ring outline */}
              <div
                aria-hidden
                className="pointer-events-none absolute left-1/2 top-1/2 h-[156px] w-[156px] -translate-x-1/2 -translate-y-1/2 rounded-full border border-slate-700/60"
                style={{
                  boxShadow:
                    "inset 0 0 24px hsl(var(--brand-from) / 0.08)",
                }}
              />
              <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
                <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-400">
                  Total Assets
                </p>
                <p className="font-display text-xl font-bold gradient-text">
                  {maskValue(inr(total), hidden)}
                </p>
                <p className="mt-0.5 text-[10px] text-slate-500">
                  {data.length} buckets
                </p>
              </div>
            </div>
            <ul className="space-y-3">
              {data.map((d) => {
                const pct = total > 0 ? (d.value / total) * 100 : 0;
                return (
                  <li key={d.key} className="space-y-1.5">
                    <div className="flex items-center justify-between text-sm">
                      <span className="flex items-center gap-2 text-slate-200">
                        <span
                          aria-hidden
                          className="h-2.5 w-2.5 rounded-full"
                          style={{
                            background: `linear-gradient(135deg, ${d.from}, ${d.to})`,
                            boxShadow: `0 0 10px ${d.to}`,
                          }}
                        />
                        <span className="text-[13px] font-medium">{d.label}</span>
                      </span>
                      <span className="text-[11px] font-semibold tabular-nums text-slate-300">
                        {pct.toFixed(1)}%
                      </span>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-800/70">
                      <div
                        className="h-1.5 rounded-full transition-[width] duration-700"
                        style={{
                          width: `${Math.min(100, pct)}%`,
                          background: `linear-gradient(90deg, ${d.from}, ${d.to})`,
                          boxShadow: `0 0 12px ${d.to}`,
                        }}
                      />
                    </div>
                  </li>
                );
              })}
            </ul>
          </div>
        )}
      </PanelContent>
    </Panel>
  );
}
