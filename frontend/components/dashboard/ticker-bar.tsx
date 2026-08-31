"use client";

import * as React from "react";
import { ChevronRight } from "lucide-react";

import { api, ApiError } from "@/lib/api";
import { cn } from "@/lib/utils";

export interface TickerData {
  symbol: string;
  label: string;
  value: string;
  changePct: number | null;
  hint?: string;
}

const STATIC_TICKERS: TickerData[] = [
  { symbol: "NIFTY", label: "NIFTY 50", value: "—", changePct: null },
  { symbol: "SENSEX", label: "SENSEX", value: "—", changePct: null },
  { symbol: "USDINR", label: "USD/INR", value: "—", changePct: null },
  { symbol: "GOLD", label: "GOLD (USD/oz)", value: "—", changePct: null },
  { symbol: "CRUDE", label: "CRUDE OIL", value: "—", changePct: null },
];

function fmtPct(n: number): string {
  const sign = n >= 0 ? "▲" : "▼";
  return `${sign} ${Math.abs(n).toFixed(2)}%`;
}

function fmtValue(value: string | null, symbol: string): string {
  if (value === null) return "—";
  const n = Number(value);
  if (!Number.isFinite(n)) return value;
  // USD/INR & change-pct numbers get 2 dp; large index numbers get thousands separator + 2 dp.
  const dp = symbol === "USDINR" ? 2 : n >= 1000 ? 2 : 2;
  return n.toLocaleString(undefined, {
    minimumFractionDigits: dp,
    maximumFractionDigits: dp,
  });
}

function TickerTile({ t }: { t: TickerData }) {
  const positive = (t.changePct ?? 0) >= 0;
  return (
    <div className="group relative flex min-w-[176px] shrink-0 items-center justify-between gap-3 overflow-hidden rounded-xl border border-slate-800/70 bg-slate-900/50 px-3.5 py-2 backdrop-blur-md transition-all hover:-translate-y-0.5 hover:border-slate-700">
      {/* Side accent */}
      <span
        aria-hidden
        className="absolute left-0 top-1/2 h-6 w-0.5 -translate-y-1/2 rounded-r-full"
        style={{
          background: positive ? "hsl(155 80% 55%)" : "hsl(350 85% 65%)",
          boxShadow: positive
            ? "0 0 8px hsl(155 80% 55% / 0.8)"
            : "0 0 8px hsl(350 85% 65% / 0.8)",
        }}
      />
      <div className="min-w-0">
        <p className="text-[9px] font-semibold uppercase tracking-[0.14em] text-slate-500">
          {t.label}
        </p>
        <p className="font-display text-[15px] font-semibold leading-tight text-slate-50">
          {t.value}
        </p>
      </div>
      {t.changePct !== null && (
        <span
          className={cn(
            "shrink-0 text-[11px] font-semibold tabular-nums",
            positive ? "text-emerald-300" : "text-rose-300",
          )}
          style={{
            textShadow: positive
              ? "0 0 10px hsl(155 80% 55% / 0.5)"
              : "0 0 10px hsl(350 85% 65% / 0.5)",
          }}
        >
          {fmtPct(t.changePct)}
        </span>
      )}
    </div>
  );
}

/**
 * Horizontal market ticker bar. Fetches live indices from the backend on
 * mount and refreshes every 60s. Pass `tickers` to override (e.g. for tests).
 */
export function TickerBar({ tickers }: { tickers?: TickerData[] }) {
  const [items, setItems] = React.useState<TickerData[]>(
    tickers ?? STATIC_TICKERS,
  );

  React.useEffect(() => {
    if (tickers) return; // controlled mode
    let cancelled = false;
    const load = async () => {
      try {
        const rows = await api.marketIndices();
        if (cancelled) return;
        setItems(
          rows.map((r) => ({
            symbol: r.symbol,
            label: r.label,
            value: fmtValue(r.value, r.symbol),
            changePct: r.change_pct,
          })),
        );
      } catch (err) {
        if (err instanceof ApiError) return; // keep placeholders silently
      }
    };
    load();
    const id = window.setInterval(load, 60_000);
    return () => {
      cancelled = true;
      window.clearInterval(id);
    };
  }, [tickers]);

  return (
    <div className="relative">
      <div className="flex items-center gap-3 overflow-x-auto px-1 pb-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
        {items.map((t) => (
          <TickerTile key={t.symbol} t={t} />
        ))}
      </div>
      <button
        type="button"
        aria-label="Scroll ticker"
        title="More markets coming soon"
        className="absolute right-0 top-1/2 inline-flex h-9 w-9 -translate-y-1/2 items-center justify-center rounded-full border border-slate-700/70 bg-slate-900/80 text-slate-300 backdrop-blur-sm hover:bg-slate-800/80"
      >
        <ChevronRight className="h-4 w-4" />
      </button>
    </div>
  );
}
