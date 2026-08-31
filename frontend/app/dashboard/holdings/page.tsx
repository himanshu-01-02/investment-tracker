"use client";

import { Fragment, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { TBody, TD, TH, THead, TR, Table } from "@/components/ui/table";
import { ApiError, api, type Holding } from "@/lib/api";
import { maskValue, usePrivacy } from "@/lib/privacy";

function fmt(n: string, dp = 2): string {
  const v = Number(n);
  if (!Number.isFinite(v)) return n;
  return v.toLocaleString(undefined, { minimumFractionDigits: dp, maximumFractionDigits: dp });
}

export default function HoldingsPage() {
  const { hidden } = usePrivacy();
  const [items, setItems] = useState<Holding[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [includeClosed, setIncludeClosed] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editValue, setEditValue] = useState<string>("");
  const [editTicker, setEditTicker] = useState<string>("");
  const [editIsin, setEditIsin] = useState<string>("");
  const [editName, setEditName] = useState<string>("");
  const [saving, setSaving] = useState(false);
  const [editError, setEditError] = useState<string | null>(null);

  const reload = () => {
    setItems(null);
    api
      .getHoldings({ include_closed: includeClosed })
      .then((r) => setItems(r.items))
      .catch((err) => setError(err instanceof ApiError ? err.message : "Failed to load holdings"));
  };

  useEffect(reload, [includeClosed]);

  function startEdit(h: Holding) {
    setEditingId(h.asset_id);
    setEditValue(h.latest_price_native ?? "");
    setEditTicker(h.ticker ?? "");
    setEditIsin(h.isin ?? "");
    setEditName(h.asset_name);
    setEditError(null);
  }

  function cancelEdit() {
    setEditingId(null);
    setEditValue("");
    setEditTicker("");
    setEditIsin("");
    setEditName("");
    setEditError(null);
  }

  async function saveManualPrice(asset_id: number) {
    setSaving(true);
    setEditError(null);
    try {
      await api.setManualPrice({ asset_id, close_native: editValue });
      cancelEdit();
      reload();
    } catch (err) {
      setEditError(err instanceof ApiError ? err.message : "Save failed");
    } finally {
      setSaving(false);
    }
  }

  async function clearManual(asset_id: number) {
    setSaving(true);
    setEditError(null);
    try {
      await api.clearManualPrice(asset_id);
      cancelEdit();
      reload();
    } catch (err) {
      setEditError(err instanceof ApiError ? err.message : "Clear failed");
    } finally {
      setSaving(false);
    }
  }

  async function toggleExcluded(asset_id: number, current: boolean) {
    setSaving(true);
    setEditError(null);
    try {
      await api.updateAsset(asset_id, { excluded_from_portfolio: !current });
      cancelEdit();
      reload();
    } catch (err) {
      setEditError(err instanceof ApiError ? err.message : "Update failed");
    } finally {
      setSaving(false);
    }
  }

  async function saveRename(asset_id: number, original: Holding) {
    const tickerChanged = (editTicker || null) !== (original.ticker ?? null);
    const isinChanged = (editIsin || null) !== (original.isin ?? null);
    const nameChanged = editName.trim() !== original.asset_name;
    if (!tickerChanged && !isinChanged && !nameChanged) {
      cancelEdit();
      return;
    }
    if (!editName.trim()) {
      setEditError("Name cannot be empty");
      return;
    }
    setSaving(true);
    setEditError(null);
    try {
      await api.updateAsset(asset_id, {
        ticker: editTicker.trim() || null,
        isin: editIsin.trim().toUpperCase() || null,
        name: editName.trim(),
      });
      // If the symbol/ISIN changed, kick off the right price provider so
      // a fresh price lands without waiting for the next scheduled refresh.
      // Mutual funds match by ISIN against AMFI; equities match by ticker.
      if (tickerChanged || isinChanged) {
        const isMutualFund = original.asset_class.startsWith("mf_");
        const source = isMutualFund ? "amfi" : "equity";
        try {
          await api.refreshSource(source);
        } catch {
          // Refresh failure is non-fatal; user can retry from the dashboard.
        }
      }
      cancelEdit();
      reload();
    } catch (err) {
      setEditError(err instanceof ApiError ? err.message : "Rename failed");
    } finally {
      setSaving(false);
    }
  }

  const totals = (items ?? []).reduce(
    (acc, h) => {
      if (h.excluded_from_portfolio) return acc;
      const cost = Number(h.total_cost_native);
      const realized = Number(h.realized_pnl_native);
      const divs = Number(h.dividends_received_native);
      const qty = Number(h.qty);
      const px = h.latest_price_native ? Number(h.latest_price_native) : null;
      const mv = px !== null ? qty * px : 0;
      if (h.currency === "INR") {
        acc.costINR += cost;
        acc.realizedINR += realized;
        acc.divsINR += divs;
        acc.mvINR += mv;
      } else {
        acc.costUSD += cost;
        acc.realizedUSD += realized;
        acc.divsUSD += divs;
        acc.mvUSD += mv;
      }
      return acc;
    },
    {
      costINR: 0,
      realizedINR: 0,
      divsINR: 0,
      mvINR: 0,
      costUSD: 0,
      realizedUSD: 0,
      divsUSD: 0,
      mvUSD: 0,
    },
  );

  return (
    <>
      <Card>
        <CardHeader>
          <CardTitle>Current holdings</CardTitle>
          <CardDescription>
            Derived live from your transactions via the FIFO engine. Click a price to override
            it (e.g. for illiquid stocks Yahoo doesn&apos;t price correctly). Manual prices are
            preserved across automatic refreshes.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <label className="inline-flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={includeClosed}
              onChange={(e) => setIncludeClosed(e.target.checked)}
            />
            Include fully-sold positions
          </label>

          {error && <p className="text-sm text-destructive">{error}</p>}
          {items === null && !error && <p className="text-sm text-muted-foreground">Loading…</p>}
          {items && items.length === 0 && (
            <p className="text-sm text-muted-foreground">
              No holdings yet. Add accounts, assets, and transactions to populate this view.
            </p>
          )}

          {items && items.length > 0 && (
            <Table>
              <THead>
                <TR>
                  <TH>Asset</TH>
                  <TH>Class</TH>
                  <TH className="text-right">Qty</TH>
                  <TH className="text-right">Avg cost</TH>
                  <TH className="text-right">Latest price</TH>
                  <TH className="text-right">Market value</TH>
                  <TH className="text-right">Unrealized P&amp;L</TH>
                  <TH className="text-right">Realized P&amp;L</TH>
                  <TH>Ccy</TH>
                  <TH></TH>
                </TR>
              </THead>
              <TBody>
                {items.map((h) => {
                  const qty = Number(h.qty);
                  const avg = Number(h.avg_cost_native);
                  const px = h.latest_price_native ? Number(h.latest_price_native) : null;
                  const mv = px !== null ? qty * px : null;
                  const unr = mv !== null ? mv - qty * avg : null;
                  const isEditing = editingId === h.asset_id;
                  return (
                    <Fragment key={h.asset_id}>
                      <TR
                        className={
                          h.excluded_from_portfolio
                            ? "opacity-50 [&_td]:line-through"
                            : undefined
                        }
                      >
                        <TD className="!no-underline">
                          <div className="flex items-center gap-2 font-medium">
                            <span className={h.excluded_from_portfolio ? "line-through" : ""}>
                              {h.asset_name}
                            </span>
                            {h.excluded_from_portfolio && (
                              <span className="rounded bg-muted px-1.5 py-0.5 text-[10px] uppercase text-muted-foreground">
                                excluded
                              </span>
                            )}
                          </div>
                          <div className="text-xs text-muted-foreground">
                            {h.ticker ?? h.isin ?? ""}
                          </div>
                        </TD>
                        <TD className="text-xs uppercase text-muted-foreground">
                          {h.asset_class}
                        </TD>
                        <TD className="text-right">{fmt(h.qty, 4)}</TD>
                        <TD className="text-right">{maskValue(fmt(h.avg_cost_native, 4), hidden)}</TD>
                        <TD className="text-right">
                          {h.latest_price_native ? (
                            <span className={h.manual_price ? "text-amber-300" : ""}>
                              {maskValue(fmt(h.latest_price_native, 4), hidden)}
                              {h.manual_price && (
                                <span className="ml-1 text-[10px] uppercase">manual</span>
                              )}
                            </span>
                          ) : (
                            <span className="text-muted-foreground">—</span>
                          )}
                        </TD>
                        <TD className="text-right">
                          {mv !== null ? maskValue(fmt(String(mv)), hidden) : "—"}
                        </TD>
                        <TD
                          className={`text-right ${
                            unr !== null && unr < 0
                              ? "text-rose-400"
                              : unr !== null && unr > 0
                                ? "text-emerald-400"
                                : ""
                          }`}
                        >
                          {unr !== null ? maskValue(fmt(String(unr)), hidden) : "—"}
                        </TD>
                        <TD className="text-right">{maskValue(fmt(h.realized_pnl_native), hidden)}</TD>
                        <TD>{h.currency}</TD>
                        <TD>
                          {!isEditing && (
                            <Button
                              variant="ghost"
                              className="h-7 px-2 py-0 text-xs"
                              onClick={() => startEdit(h)}
                              disabled={saving}
                            >
                              Edit
                            </Button>
                          )}
                        </TD>
                      </TR>
                      {isEditing && (
                        <TR>
                          <TD colSpan={10}>
                            <div className="flex flex-col gap-2 rounded border border-border bg-muted/30 p-2">
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="text-sm font-medium">Rename / change ticker:</span>
                                <Input
                                  type="text"
                                  className="w-40"
                                  value={editTicker}
                                  onChange={(e) => setEditTicker(e.target.value.toUpperCase())}
                                  placeholder="Ticker (e.g. CCAVENUE)"
                                />
                                <Input
                                  type="text"
                                  className="w-44"
                                  value={editIsin}
                                  onChange={(e) => setEditIsin(e.target.value.toUpperCase())}
                                  placeholder="ISIN (for MF auto-NAV)"
                                  maxLength={20}
                                  title="Set the AMFI ISIN to enable automatic NAV refresh for this mutual fund."
                                />
                                <Input
                                  type="text"
                                  className="w-64"
                                  value={editName}
                                  onChange={(e) => setEditName(e.target.value)}
                                  placeholder="Display name"
                                />
                                <Button
                                  variant="outline"
                                  className="h-8 px-3 py-0 text-xs"
                                  onClick={() => saveRename(h.asset_id, h)}
                                  disabled={saving}
                                  title="Update ticker/ISIN/name and refresh price (use when a stock has been renamed, e.g. INFIBEAM → CCAVENUE, or to wire an MF to AMFI by ISIN)"
                                >
                                  {saving ? "Saving…" : "Save rename + refresh"}
                                </Button>
                              </div>
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="text-sm">
                                  Set latest price for <strong>{h.asset_name}</strong>:
                                </span>
                                <Input
                                  type="number"
                                  step="0.0001"
                                  min="0"
                                  className="w-32"
                                  value={editValue}
                                  onChange={(e) => setEditValue(e.target.value)}
                                  placeholder="e.g. 245.30"
                                />
                                <span className="text-xs text-muted-foreground">{h.currency}</span>
                                <Button
                                  className="h-8 px-3 py-0 text-xs"
                                  onClick={() => saveManualPrice(h.asset_id)}
                                  disabled={saving || !editValue}
                                >
                                  {saving ? "Saving…" : "Save (manual)"}
                                </Button>
                                {h.manual_price && (
                                  <Button
                                    variant="outline"
                                    className="h-8 px-3 py-0 text-xs"
                                    onClick={() => clearManual(h.asset_id)}
                                    disabled={saving}
                                    title="Re-enable Yahoo auto-refresh for this asset"
                                  >
                                    Switch back to auto
                                  </Button>
                                )}
                                <Button
                                  variant="outline"
                                  className="h-8 px-3 py-0 text-xs"
                                  onClick={() => toggleExcluded(h.asset_id, h.excluded_from_portfolio)}
                                  disabled={saving}
                                  title={
                                    h.excluded_from_portfolio
                                      ? "Show in portfolio totals again"
                                      : "Hide from portfolio totals (delisted / illiquid stock)"
                                  }
                                >
                                  {h.excluded_from_portfolio
                                    ? "Include in totals"
                                    : "Exclude from totals"}
                                </Button>
                                <Button
                                  variant="ghost"
                                  className="h-8 px-3 py-0 text-xs"
                                  onClick={cancelEdit}
                                  disabled={saving}
                                >
                                  Cancel
                                </Button>
                              </div>
                              {editError && (
                                <span className="text-sm text-destructive">{editError}</span>
                              )}
                            </div>
                          </TD>
                        </TR>
                      )}
                    </Fragment>
                  );
                })}
              </TBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>INR totals</CardTitle>
          </CardHeader>
          <CardContent className="space-y-1 text-sm">
            <div>Total cost: {maskValue(`₹${fmt(String(totals.costINR))}`, hidden)}</div>
            <div>Market value: {maskValue(`₹${fmt(String(totals.mvINR))}`, hidden)}</div>
            <div>Realized P&amp;L: {maskValue(`₹${fmt(String(totals.realizedINR))}`, hidden)}</div>
            <div>Dividends received: {maskValue(`₹${fmt(String(totals.divsINR))}`, hidden)}</div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>USD totals</CardTitle>
          </CardHeader>
          <CardContent className="space-y-1 text-sm">
            <div>Total cost: {maskValue(`$${fmt(String(totals.costUSD))}`, hidden)}</div>
            <div>Market value: {maskValue(`$${fmt(String(totals.mvUSD))}`, hidden)}</div>
            <div>Realized P&amp;L: {maskValue(`$${fmt(String(totals.realizedUSD))}`, hidden)}</div>
            <div>Dividends received: {maskValue(`$${fmt(String(totals.divsUSD))}`, hidden)}</div>
          </CardContent>
        </Card>
      </div>
    </>
  );
}
