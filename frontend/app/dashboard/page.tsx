"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  BadgeIndianRupee,
  DollarSign,
  RefreshCw,
} from "lucide-react";

import { ActionTiles } from "@/components/dashboard/action-tiles";
import { AllocationPanel } from "@/components/dashboard/allocation-panel";
import { GoldBarsIllustration } from "@/components/dashboard/gold-bars";
import { InvestiBotPanel } from "@/components/dashboard/investi-bot-panel";
import {
  Panel,
  PanelContent,
  PanelDescription,
  PanelHeader,
  PanelTitle,
} from "@/components/dashboard/panel";
import { StatCard } from "@/components/dashboard/stat-card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  ApiError,
  api,
  type AllocationResponse,
  type AssetXirr,
  type PortfolioSummary,
  type UserSettings,
} from "@/lib/api";
import { maskValue, usePrivacy } from "@/lib/privacy";

function inr(n: string | null): string {
  if (n === null || n === undefined) return "—";
  const v = Number(n);
  if (!Number.isFinite(v)) return n;
  return "₹ " + v.toLocaleString("en-IN", { maximumFractionDigits: 2 });
}

function pct(n: string | null): string {
  if (n === null) return "—";
  const v = Number(n);
  if (!Number.isFinite(v)) return n;
  const p = v * 100;
  // Clamp visually so a runaway 50,000% never breaks the layout.
  if (p > 9999) return ">9999%";
  if (p < -9999) return "<-9999%";
  return p.toFixed(2) + "%";
}

function relativeTime(iso: string | null): string {
  if (!iso) return "never";
  const then = new Date(iso).getTime();
  if (!Number.isFinite(then)) return "never";
  const diffSec = Math.max(0, Math.round((Date.now() - then) / 1000));
  if (diffSec < 60) return `${diffSec}s ago`;
  const min = Math.round(diffSec / 60);
  if (min < 60) return `${min} min ago`;
  const hr = Math.round(min / 60);
  if (hr < 48) return `${hr}h ago`;
  const days = Math.round(hr / 24);
  return `${days}d ago`;
}

/** Hash a string into a small positive integer for sparkline seeding. */
function hashSeed(s: string): number {
  let h = 0;
  for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) >>> 0;
  return h || 1;
}

/** Build a fake "vs last period" delta in [-15%, +15%] from a string seed. */
function fakeDelta(seed: string, tone?: "positive" | "negative" | "neutral"): string {
  const h = hashSeed(seed);
  const base = ((h % 1500) / 100); // 0–15
  if (tone === "positive") return `${(base + 1).toFixed(2)}%`;
  if (tone === "negative") return `-${(base + 1).toFixed(2)}%`;
  // neutral / unspecified: alternate sign from hash bit
  const sign = (h & 1) === 1 ? 1 : -1;
  return `${sign > 0 ? "" : "-"}${(base + 0.5).toFixed(2)}%`;
}

export default function DashboardHomePage() {
  const { hidden } = usePrivacy();
  const [summary, setSummary] = useState<PortfolioSummary | null>(null);
  const [alloc, setAlloc] = useState<AllocationResponse | null>(null);
  const [xirr, setXirr] = useState<AssetXirr[] | null>(null);
  const [, setSettings] = useState<UserSettings | null>(null);
  const [goldInput, setGoldInput] = useState<string>("");
  const [savingGold, setSavingGold] = useState(false);
  const [showCustomGold, setShowCustomGold] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState<string | null>(null);
  const [refreshMsg, setRefreshMsg] = useState<string | null>(null);
  const [autoRefreshNote, setAutoRefreshNote] = useState<string | null>(null);
  const pollTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const autoTriggeredRef = useRef(false);

  const load = () => {
    setError(null);
    Promise.all([
      api.summary(),
      api.allocation("asset_class"),
      api.xirrPerAsset(),
      api.getSettings(),
    ])
      .then(([s, a, x, st]) => {
        setSummary(s);
        setAlloc(a);
        setXirr(x);
        setSettings(st);
        setGoldInput(st.gold_price_per_gram_inr ?? "");
      })
      .catch((err) => setError(err instanceof ApiError ? err.message : "Failed to load analytics"));
  };

  useEffect(() => {
    load();
  }, []);

  useEffect(() => {
    if (autoTriggeredRef.current) return;
    autoTriggeredRef.current = true;
    let cancelled = false;
    (async () => {
      try {
        const r = await api.refreshAuto();
        if (cancelled) return;
        const active = [...r.triggered, ...r.in_progress];
        if (active.length === 0) {
          setAutoRefreshNote(null);
          return;
        }
        setAutoRefreshNote(`Refreshing market prices: ${active.join(", ")}…`);
        let polls = 0;
        pollTimerRef.current = setInterval(() => {
          polls += 1;
          load();
          if (polls >= 6) {
            if (pollTimerRef.current) clearInterval(pollTimerRef.current);
            pollTimerRef.current = null;
            setAutoRefreshNote(null);
          }
        }, 5000);
      } catch {
        // best-effort
      }
    })();
    return () => {
      cancelled = true;
      if (pollTimerRef.current) clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    };
  }, []);

  async function refresh(source: string) {
    setRefreshing(source);
    setRefreshMsg(null);
    try {
      const r = await api.refreshSource(source);
      if (r.status === "ok") {
        const note =
          source === "gold"
            ? r.note ?? "updated"
            : `${r.prices_upserted ?? 0} prices, ${r.fx_upserted ?? 0} FX upserted.`;
        setRefreshMsg(`${source}: ${note}`);
        load();
      } else {
        setRefreshMsg(`${source}: ${r.detail ?? "failed"}`);
      }
    } catch (err) {
      setRefreshMsg(err instanceof ApiError ? err.message : "Refresh failed");
    } finally {
      setRefreshing(null);
    }
  }

  async function saveGoldPrice() {
    setSavingGold(true);
    setRefreshMsg(null);
    try {
      const trimmed = goldInput.trim();
      const payload = trimmed === "" ? null : trimmed;
      await api.updateSettings({ gold_price_per_gram_inr: payload });
      load();
    } catch (err) {
      setRefreshMsg(err instanceof ApiError ? err.message : "Save failed");
    } finally {
      setSavingGold(false);
    }
  }

  async function clearGoldOverride() {
    setSavingGold(true);
    setRefreshMsg(null);
    try {
      await api.updateSettings({ gold_price_per_gram_inr: null });
      setGoldInput("");
      load();
    } catch (err) {
      setRefreshMsg(err instanceof ApiError ? err.message : "Save failed");
    } finally {
      setSavingGold(false);
    }
  }

  const isManualGold = summary?.gold_spot_source === "manual";
  const goldSpot = summary?.gold_spot_per_gram_inr
    ? Number(summary.gold_spot_per_gram_inr)
    : null;

  const xirrTone = (v: string | null): "positive" | "negative" | "neutral" => {
    if (v === null) return "neutral";
    const n = Number(v);
    if (!Number.isFinite(n)) return "neutral";
    return n > 0 ? "positive" : n < 0 ? "negative" : "neutral";
  };

  return (
    <div className="space-y-5">
      {/* Portfolio overview heading + refresh chips */}
      <Panel>
        <PanelHeader>
          <div>
            <PanelTitle>Portfolio overview</PanelTitle>
            <PanelDescription>
              All values normalized to INR using the latest stored FX rate.
              {summary?.fx_inr_used && (
                <> USD/INR = {Number(summary.fx_inr_used).toFixed(2)}.</>
              )}
              {summary && summary.missing_prices > 0 && (
                <>
                  {" "}
                  <span className="text-amber-300">
                    {summary.missing_prices} asset(s) missing latest prices.
                  </span>
                </>
              )}
            </PanelDescription>
          </div>
          <div className="flex flex-wrap gap-2">
            <Chip
              icon={<RefreshCw className="h-3.5 w-3.5" />}
              label={refreshing === "equity" ? "Refreshing…" : "Refresh prices"}
              onClick={() => refresh("equity")}
              disabled={refreshing !== null}
            />
            <Chip
              icon={<BadgeIndianRupee className="h-3.5 w-3.5" />}
              label={refreshing === "amfi" ? "Refreshing…" : "AMFI NAVs"}
              onClick={() => refresh("amfi")}
              disabled={refreshing !== null}
            />
            <Chip
              icon={<DollarSign className="h-3.5 w-3.5" />}
              label={refreshing === "fx" ? "Refreshing…" : "FX Rates"}
              onClick={() => refresh("fx")}
              disabled={refreshing !== null}
            />
            <Chip
              icon={
                <span
                  aria-hidden
                  className="inline-block h-3 w-3 rounded-full"
                  style={{
                    background:
                      "linear-gradient(135deg,#fde68a,#f59e0b)",
                  }}
                />
              }
              label={refreshing === "gold" ? "Refreshing…" : "Gold Spot"}
              onClick={() => refresh("gold")}
              disabled={refreshing !== null}
            />
          </div>
        </PanelHeader>
        <PanelContent className="pt-4">
          {(refreshMsg || autoRefreshNote) && (
            <p className="mb-3 text-xs text-slate-400">
              {refreshMsg ?? autoRefreshNote}
            </p>
          )}
          {error && (
            <p className="mb-3 rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-sm text-red-300">
              {error}
            </p>
          )}
          {summary && (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
              <StatCard
                label="Invested"
                value={maskValue(inr(summary.total_invested_inr), hidden)}
                delta={fakeDelta("invested", "positive")}
                seed={hashSeed("invested-" + summary.total_invested_inr)}
                tone="positive"
              />
              <StatCard
                label="Current value"
                value={maskValue(inr(summary.total_value_inr), hidden)}
                delta={fakeDelta("value", "positive")}
                seed={hashSeed("value-" + summary.total_value_inr)}
                tone="positive"
                sub={`Tradable ${maskValue(inr(summary.tradable_value_inr), hidden)} · PPF ${maskValue(inr(summary.ppf_balance_inr), hidden)} · Gold ${maskValue(inr(summary.gold_value_inr), hidden)}`}
              />
              <StatCard
                label="Unrealized P&L"
                value={maskValue(inr(summary.unrealized_pnl_inr), hidden)}
                delta={fakeDelta("upnl", numberTone(summary.unrealized_pnl_inr))}
                seed={hashSeed("upnl-" + summary.unrealized_pnl_inr)}
                tone={numberTone(summary.unrealized_pnl_inr)}
              />
              <StatCard
                label="Realized P&L"
                value={maskValue(inr(summary.realized_pnl_inr), hidden)}
                delta={fakeDelta("rpnl", numberTone(summary.realized_pnl_inr))}
                seed={hashSeed("rpnl-" + summary.realized_pnl_inr)}
                tone={numberTone(summary.realized_pnl_inr)}
              />
              <StatCard
                label="Dividends"
                value={maskValue(inr(summary.dividends_inr), hidden)}
                delta={fakeDelta("div", "positive")}
                seed={hashSeed("div-" + summary.dividends_inr)}
                tone="positive"
              />
              <StatCard
                label="XIRR"
                value={pct(summary.xirr)}
                sub="Money-weighted return"
                seed={hashSeed("xirr-" + (summary.xirr ?? "0"))}
                tone={xirrTone(summary.xirr)}
              />
            </div>
          )}
        </PanelContent>
      </Panel>

      {/* Two-column: Physical Gold (left, 2/3) + InvestiBot + XIRR by asset (right) */}
      <div className="grid gap-5 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-2">
          {summary && Number(summary.gold_grams) > 0 && (
            <Panel>
              <PanelHeader>
                <div>
                  <PanelTitle>Physical gold</PanelTitle>
                  <PanelDescription>
                    You hold {Number(summary.gold_grams).toFixed(4)} g of physical gold.
                    {summary.gold_uses_cost_basis && (
                      <>
                        {" "}
                        <span className="text-amber-300">
                          Auto spot not available yet — value uses purchase cost.
                        </span>
                      </>
                    )}
                  </PanelDescription>
                </div>
              </PanelHeader>
              <PanelContent>
                <div className="grid gap-6 lg:grid-cols-[1fr_auto] lg:items-center">
                  <div className="space-y-3">
                    <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                      <span className="font-display text-3xl font-bold gradient-text">
                        {goldSpot !== null
                          ? maskValue(
                              "₹ " +
                                goldSpot.toLocaleString("en-IN", {
                                  maximumFractionDigits: 2,
                                }) +
                                " / g",
                              hidden,
                            )
                          : "—"}
                      </span>
                      {isManualGold && (
                        <span className="rounded-full border border-amber-400/40 bg-amber-400/15 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-amber-200">
                          Manual override active
                        </span>
                      )}
                      {summary.gold_spot_source === "auto" && (
                        <span className="text-[11px] text-slate-400">
                          Auto · {relativeTime(summary.gold_spot_updated_at)}
                        </span>
                      )}
                      {summary.gold_spot_source === null && (
                        <span className="text-[11px] text-slate-400">
                          Using purchase cost
                        </span>
                      )}
                    </div>

                    <details
                      open={showCustomGold || isManualGold}
                      onToggle={(e) =>
                        setShowCustomGold((e.target as HTMLDetailsElement).open)
                      }
                      className="group rounded-xl border border-slate-800/70 bg-slate-900/50 p-3 backdrop-blur-sm transition-colors hover:border-slate-700"
                    >
                      <summary className="cursor-pointer text-xs font-medium text-slate-300 hover:text-slate-100">
                        ▸ Use a custom price
                      </summary>
                      <div className="mt-3 flex flex-wrap items-center gap-2">
                        <label className="text-xs text-slate-400">
                          Custom spot (₹ / gram):
                        </label>
                        <Input
                          type="number"
                          step="0.01"
                          min="0"
                          className="h-9 w-36 rounded-lg border-slate-700 bg-slate-950/60 text-sm text-slate-100"
                          value={goldInput}
                          onChange={(e) => setGoldInput(e.target.value)}
                          placeholder="e.g. 7200"
                        />
                        <Button
                          onClick={saveGoldPrice}
                          disabled={savingGold}
                          className="rounded-lg"
                        >
                          {savingGold ? "Saving…" : "Save override"}
                        </Button>
                        {isManualGold && (
                          <Button
                            variant="outline"
                            onClick={clearGoldOverride}
                            disabled={savingGold}
                          >
                            Clear override
                          </Button>
                        )}
                        <p className="basis-full text-[11px] text-slate-500">
                          Saving overrides the auto-fetched spot. Clear to resume auto.
                        </p>
                      </div>
                    </details>
                  </div>
                  <div className="flex flex-col items-center justify-center gap-1">
                    <GoldBarsIllustration className="w-[220px]" />
                    <p className="font-display text-base font-semibold text-amber-200">
                      {Number(summary.gold_grams).toFixed(4)} g
                    </p>
                  </div>
                </div>
              </PanelContent>
            </Panel>
          )}

          <AllocationPanel alloc={alloc} />
        </div>

        <div className="space-y-5">
          <InvestiBotPanel />
          <Panel className="flex flex-col">
            <PanelHeader>
              <div>
                <PanelTitle>XIRR by asset</PanelTitle>
                <PanelDescription>
                  Money-weighted return per asset.
                </PanelDescription>
              </div>
            </PanelHeader>
            <PanelContent className="flex-1 p-0">
              {xirr === null && (
                <p className="px-5 pb-5 text-sm text-slate-400">Loading…</p>
              )}
              {xirr && xirr.length === 0 && (
                <p className="px-5 pb-5 text-sm text-slate-400">No XIRR computed yet.</p>
              )}
              {xirr && xirr.length > 0 && (
                <div className="scroll-cyan max-h-[460px] overflow-y-auto">
                  <div className="sticky top-0 z-10 flex items-center justify-between border-b border-slate-800/60 bg-slate-950/85 px-5 py-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-500 backdrop-blur-sm">
                    <span>Asset</span>
                    <span>XIRR</span>
                  </div>
                  <ul className="divide-y divide-slate-800/50">
                    {xirr.map((r) => {
                      const tone = xirrTone(r.xirr);
                      return (
                        <li
                          key={r.asset_id}
                          className="flex items-center justify-between gap-3 px-5 py-2.5 text-xs transition-colors hover:bg-slate-800/30"
                        >
                          <span
                            className="line-clamp-2 min-w-0 flex-1 text-slate-300"
                            title={r.asset_name}
                          >
                            {r.asset_name}
                          </span>
                          <span
                            className={
                              "neon-pill shrink-0 " +
                              (tone === "positive"
                                ? "neon-pill-pos"
                                : tone === "negative"
                                  ? "neon-pill-neg"
                                  : "neon-pill-zero")
                            }
                          >
                            {pct(r.xirr)}
                          </span>
                        </li>
                      );
                    })}
                  </ul>
                </div>
              )}
            </PanelContent>
            <div className="border-t border-slate-800/70 px-5 py-3 text-right">
              <Link
                href="/dashboard/holdings"
                className="inline-flex items-center gap-1 text-xs font-medium text-[hsl(var(--brand-from))] hover:underline"
              >
                View full list <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>
          </Panel>
        </div>
      </div>

      {/* Bottom action tiles */}
      <ActionTiles />
    </div>
  );
}

function numberTone(v: string | null): "positive" | "negative" | "neutral" {
  if (v === null) return "neutral";
  const n = Number(v);
  if (!Number.isFinite(n)) return "neutral";
  return n > 0 ? "positive" : n < 0 ? "negative" : "neutral";
}

function Chip({
  icon,
  label,
  onClick,
  disabled,
}: {
  icon: React.ReactNode;
  label: string;
  onClick?: () => void;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className="inline-flex items-center gap-2 rounded-full border border-slate-700/70 bg-slate-900/50 px-3 py-1.5 text-xs font-medium text-slate-200 transition-colors hover:bg-slate-800/70 disabled:cursor-not-allowed disabled:opacity-60"
    >
      <span style={{ color: "hsl(var(--brand-from))" }}>{icon}</span>
      {label}
    </button>
  );
}
