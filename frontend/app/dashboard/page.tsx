"use client";

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { TBody, TD, TH, THead, TR, Table } from "@/components/ui/table";
import {
  ApiError,
  api,
  type AllocationResponse,
  type AssetXirr,
  type PortfolioSummary,
  type UserSettings,
} from "@/lib/api";
import { Input } from "@/components/ui/input";

function inr(n: string | null): string {
  if (n === null || n === undefined) return "—";
  const v = Number(n);
  if (!Number.isFinite(v)) return n;
  return "₹" + v.toLocaleString("en-IN", { maximumFractionDigits: 2 });
}

function pct(n: string | null): string {
  if (n === null) return "—";
  const v = Number(n);
  if (!Number.isFinite(v)) return n;
  return (v * 100).toFixed(2) + "%";
}

function StatCard({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardDescription>{label}</CardDescription>
        <CardTitle className="text-2xl">{value}</CardTitle>
      </CardHeader>
      {sub && <CardContent className="pt-0 text-xs text-muted-foreground">{sub}</CardContent>}
    </Card>
  );
}

export default function DashboardHomePage() {
  const [summary, setSummary] = useState<PortfolioSummary | null>(null);
  const [alloc, setAlloc] = useState<AllocationResponse | null>(null);
  const [xirr, setXirr] = useState<AssetXirr[] | null>(null);
  const [settings, setSettings] = useState<UserSettings | null>(null);
  const [goldInput, setGoldInput] = useState<string>("");
  const [savingGold, setSavingGold] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState<string | null>(null);
  const [refreshMsg, setRefreshMsg] = useState<string | null>(null);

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

  useEffect(load, []);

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

  const totalAlloc = alloc ? Number(alloc.total_inr) : 0;

  return (
    <div className="space-y-6">
      {error && <p className="text-sm text-destructive">{error}</p>}

      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-semibold">Portfolio overview</h1>
          <p className="text-sm text-muted-foreground">
            All values normalized to INR using the latest stored FX rate.
            {summary?.fx_inr_used && (
              <> USD/INR = {Number(summary.fx_inr_used).toFixed(2)}.</>
            )}
            {summary && summary.missing_prices > 0 && (
              <>{" "}
                <span className="text-amber-600">
                  {summary.missing_prices} asset(s) missing latest prices.
                </span>
              </>
            )}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            disabled={refreshing !== null}
            onClick={() => refresh("equity")}
          >
            {refreshing === "equity" ? "Refreshing equities…" : "Refresh equity prices"}
          </Button>
          <Button
            variant="outline"
            disabled={refreshing !== null}
            onClick={() => refresh("amfi")}
          >
            {refreshing === "amfi" ? "Refreshing AMFI…" : "Refresh AMFI NAVs"}
          </Button>
          <Button
            variant="outline"
            disabled={refreshing !== null}
            onClick={() => refresh("fx")}
          >
            {refreshing === "fx" ? "Refreshing FX…" : "Refresh FX"}
          </Button>
          <Button
            variant="outline"
            disabled={refreshing !== null}
            onClick={() => refresh("gold")}
          >
            {refreshing === "gold" ? "Refreshing gold…" : "Refresh gold spot"}
          </Button>
        </div>
      </div>
      {refreshMsg && <p className="text-sm text-muted-foreground">{refreshMsg}</p>}

      {summary && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
          <StatCard label="Invested" value={inr(summary.total_invested_inr)} />
          <StatCard
            label="Current value"
            value={inr(summary.total_value_inr)}
            sub={`Tradable ${inr(summary.tradable_value_inr)} · PPF ${inr(summary.ppf_balance_inr)} · Gold ${inr(summary.gold_value_inr)}`}
          />
          <StatCard
            label="Unrealized P&L"
            value={inr(summary.unrealized_pnl_inr)}
          />
          <StatCard label="Realized P&L" value={inr(summary.realized_pnl_inr)} />
          <StatCard label="Dividends" value={inr(summary.dividends_inr)} />
          <StatCard label="XIRR" value={pct(summary.xirr)} sub="Money-weighted return" />
        </div>
      )}

      {summary && Number(summary.gold_grams) > 0 && (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-base">Physical gold</CardTitle>
            <CardDescription>
              You hold {Number(summary.gold_grams).toFixed(4)} g of physical gold.
              {summary.gold_uses_cost_basis && (
                <>
                  {" "}
                  <span className="text-amber-600">
                    No current spot price set — value above uses purchase cost. Set a price below
                    to see true market value.
                  </span>
                </>
              )}
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap items-center gap-2">
            <label className="text-sm">Current spot (₹ / gram):</label>
            <Input
              type="number"
              step="0.01"
              min="0"
              className="w-32"
              value={goldInput}
              onChange={(e) => setGoldInput(e.target.value)}
              placeholder="e.g. 7200"
            />
            <Button onClick={saveGoldPrice} disabled={savingGold}>
              {savingGold ? "Saving…" : "Save"}
            </Button>
            {summary.gold_spot_source === "manual" && settings?.gold_price_per_gram_inr && (
              <span className="text-xs text-muted-foreground">
                Manual override: ₹{Number(settings.gold_price_per_gram_inr).toLocaleString("en-IN")}/g.
                Clear the field and save to fall back to the auto-refreshed spot or cost basis.
              </span>
            )}
            {summary.gold_spot_source === "auto" && summary.gold_spot_per_gram_inr && (
              <span className="text-xs text-muted-foreground">
                Auto-refreshed: ₹{Number(summary.gold_spot_per_gram_inr).toLocaleString("en-IN")}/g
                {summary.gold_spot_updated_at && (
                  <> (updated {new Date(summary.gold_spot_updated_at).toLocaleString()})</>
                )}.
                Set a value above to override.
              </span>
            )}
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Allocation by asset class</CardTitle>
          <CardDescription>Portfolio weights from latest market values.</CardDescription>
        </CardHeader>
        <CardContent>
          {alloc === null && <p className="text-sm text-muted-foreground">Loading…</p>}
          {alloc && alloc.buckets.length === 0 && (
            <p className="text-sm text-muted-foreground">
              No allocation data yet. Add transactions and refresh prices.
            </p>
          )}
          {alloc && alloc.buckets.length > 0 && (
            <div className="space-y-2">
              {alloc.buckets.map((b) => {
                const v = Number(b.value_inr);
                const pctVal = totalAlloc > 0 ? (v / totalAlloc) * 100 : 0;
                return (
                  <div key={b.key} className="space-y-1">
                    <div className="flex justify-between text-sm">
                      <span className="font-medium">{b.label}</span>
                      <span className="text-muted-foreground">
                        {inr(b.value_inr)} · {pctVal.toFixed(1)}%
                      </span>
                    </div>
                    <div className="h-2 w-full rounded-full bg-muted">
                      <div
                        className="h-2 rounded-full bg-primary"
                        style={{ width: `${Math.min(100, pctVal)}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>XIRR by asset</CardTitle>
          <CardDescription>
            Money-weighted return per asset (uses BUY/SIP outflows + SELL/dividend inflows + current
            value as terminal cashflow).
          </CardDescription>
        </CardHeader>
        <CardContent>
          {xirr === null && <p className="text-sm text-muted-foreground">Loading…</p>}
          {xirr && xirr.length === 0 && (
            <p className="text-sm text-muted-foreground">No XIRR computed yet.</p>
          )}
          {xirr && xirr.length > 0 && (
            <Table>
              <THead>
                <TR>
                  <TH>Asset</TH>
                  <TH className="text-right">XIRR</TH>
                </TR>
              </THead>
              <TBody>
                {xirr.map((r) => (
                  <TR key={r.asset_id}>
                    <TD>{r.asset_name}</TD>
                    <TD className="text-right">{pct(r.xirr)}</TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
