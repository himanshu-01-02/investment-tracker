"use client";

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { TBody, TD, TH, THead, TR, Table } from "@/components/ui/table";
import {
  ApiError,
  api,
  type Asset,
  type AssetClass,
  type AssetCreate,
  type Currency,
} from "@/lib/api";

const ASSET_CLASSES: { value: AssetClass; label: string }[] = [
  { value: "equity_in", label: "Indian equity" },
  { value: "equity_us", label: "US equity" },
  { value: "etf_in", label: "Indian ETF" },
  { value: "etf_us", label: "US ETF" },
  { value: "mf_equity", label: "Mutual fund — equity" },
  { value: "mf_debt", label: "Mutual fund — debt" },
  { value: "mf_hybrid", label: "Mutual fund — hybrid" },
  { value: "gold_etf", label: "Gold ETF" },
  { value: "reit", label: "REIT" },
];

export default function AssetsPage() {
  const [items, setItems] = useState<Asset[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");

  const [name, setName] = useState("");
  const [ticker, setTicker] = useState("");
  const [isin, setIsin] = useState("");
  const [exchange, setExchange] = useState("");
  const [assetClass, setAssetClass] = useState<AssetClass>("equity_in");
  const [currency, setCurrency] = useState<Currency>("INR");
  const [submitting, setSubmitting] = useState(false);

  function load(q?: string) {
    setItems(null);
    api
      .listAssets(q)
      .then(setItems)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Failed to load"));
  }

  useEffect(() => {
    load();
  }, []);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    const body: AssetCreate = {
      name: name.trim(),
      asset_class: assetClass,
      ticker: ticker.trim() || null,
      isin: isin.trim() || null,
      exchange: exchange.trim() || null,
      currency,
    };
    try {
      await api.createAsset(body);
      setName("");
      setTicker("");
      setIsin("");
      setExchange("");
      load(search);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Create failed");
    } finally {
      setSubmitting(false);
    }
  }

  async function onDelete(id: number) {
    if (!confirm("Delete this asset? Existing transactions will block deletion.")) return;
    try {
      await api.deleteAsset(id);
      load(search);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Delete failed");
    }
  }

  return (
    <>
      <Card>
        <CardHeader>
          <CardTitle>New asset</CardTitle>
        </CardHeader>
        <form onSubmit={onSubmit}>
          <CardContent className="grid gap-3 md:grid-cols-6">
            <div className="md:col-span-2 space-y-1">
              <label className="text-sm font-medium">Name</label>
              <Input value={name} onChange={(e) => setName(e.target.value)} required />
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">Ticker</label>
              <Input value={ticker} onChange={(e) => setTicker(e.target.value)} />
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">ISIN</label>
              <Input value={isin} onChange={(e) => setIsin(e.target.value)} />
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">Exchange</label>
              <Input
                value={exchange}
                placeholder="NSE / BSE / NASDAQ"
                onChange={(e) => setExchange(e.target.value)}
              />
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">Currency</label>
              <Select
                value={currency}
                onChange={(e) => setCurrency(e.target.value as Currency)}
              >
                <option value="INR">INR</option>
                <option value="USD">USD</option>
              </Select>
            </div>
            <div className="md:col-span-3 space-y-1">
              <label className="text-sm font-medium">Class</label>
              <Select
                value={assetClass}
                onChange={(e) => setAssetClass(e.target.value as AssetClass)}
              >
                {ASSET_CLASSES.map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </Select>
            </div>
            {error && <p className="md:col-span-6 text-sm text-destructive">{error}</p>}
          </CardContent>
          <div className="px-6 pb-6">
            <Button type="submit" disabled={submitting}>
              {submitting ? "Creating…" : "Create asset"}
            </Button>
          </div>
        </form>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Assets</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <form
            className="flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              load(search);
            }}
          >
            <Input
              placeholder="Search by name, ticker, or ISIN"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <Button type="submit" variant="outline">
              Search
            </Button>
            {search && (
              <Button
                type="button"
                variant="ghost"
                onClick={() => {
                  setSearch("");
                  load();
                }}
              >
                Clear
              </Button>
            )}
          </form>

          {items === null && <p className="text-sm text-muted-foreground">Loading…</p>}
          {items && items.length === 0 && (
            <p className="text-sm text-muted-foreground">No assets.</p>
          )}
          {items && items.length > 0 && (
            <Table>
              <THead>
                <TR>
                  <TH>ID</TH>
                  <TH>Name</TH>
                  <TH>Ticker</TH>
                  <TH>ISIN</TH>
                  <TH>Class</TH>
                  <TH>Exchange</TH>
                  <TH>Ccy</TH>
                  <TH></TH>
                </TR>
              </THead>
              <TBody>
                {items.map((a) => (
                  <TR key={a.id}>
                    <TD>{a.id}</TD>
                    <TD className="font-medium">{a.name}</TD>
                    <TD>{a.ticker ?? ""}</TD>
                    <TD>{a.isin ?? ""}</TD>
                    <TD className="text-xs uppercase text-muted-foreground">{a.asset_class}</TD>
                    <TD>{a.exchange ?? ""}</TD>
                    <TD>{a.currency}</TD>
                    <TD>
                      <Button variant="outline" onClick={() => onDelete(a.id)}>
                        Delete
                      </Button>
                    </TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </>
  );
}
