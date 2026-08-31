"use client";

import { useEffect, useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { TBody, TD, TH, THead, TR, Table } from "@/components/ui/table";
import {
  ApiError,
  api,
  type Account,
  type Asset,
  type Currency,
  type Transaction,
  type TransactionCreate,
  type TransactionType,
} from "@/lib/api";
import { maskValue, usePrivacy } from "@/lib/privacy";

const TX_TYPES: { value: TransactionType; label: string }[] = [
  { value: "BUY", label: "BUY" },
  { value: "SELL", label: "SELL" },
  { value: "SIP", label: "SIP (treated as BUY)" },
  { value: "DIVIDEND", label: "DIVIDEND" },
  { value: "INTEREST", label: "INTEREST" },
  { value: "BONUS", label: "BONUS issue" },
  { value: "SPLIT", label: "SPLIT (qty = ratio)" },
];

function todayISO(): string {
  return new Date().toISOString().slice(0, 10);
}

export default function TransactionsPage() {
  const { hidden } = usePrivacy();
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [assets, setAssets] = useState<Asset[]>([]);
  const [items, setItems] = useState<Transaction[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [accountId, setAccountId] = useState<number | "">("");
  const [assetId, setAssetId] = useState<number | "">("");
  const [type, setType] = useState<TransactionType>("BUY");
  const [tradeDate, setTradeDate] = useState(todayISO());
  const [qty, setQty] = useState("");
  const [price, setPrice] = useState("");
  const [amount, setAmount] = useState("");
  const [fees, setFees] = useState("");
  const [currency, setCurrency] = useState<Currency>("INR");
  const [externalRef, setExternalRef] = useState("");
  const [notes, setNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const [filterAccount, setFilterAccount] = useState<number | "">("");

  function load() {
    setItems(null);
    api
      .listTransactions(filterAccount === "" ? {} : { account_id: filterAccount })
      .then(setItems)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Failed to load"));
  }

  useEffect(() => {
    Promise.all([api.listAccounts(), api.listAssets()])
      .then(([a, s]) => {
        setAccounts(a);
        setAssets(s);
        if (a.length > 0) setAccountId(a[0].id);
        if (s.length > 0) setAssetId(s[0].id);
      })
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : "Failed to load reference data"),
      );
  }, []);

  useEffect(() => {
    load();
  }, [filterAccount]);

  // Field requirements per tx type — purely cosmetic; the API still validates.
  const fields = useMemo(() => {
    switch (type) {
      case "BUY":
      case "SELL":
      case "SIP":
        return { qty: true, price: true, amount: false, fees: true };
      case "DIVIDEND":
      case "INTEREST":
        return { qty: false, price: false, amount: true, fees: false };
      case "BONUS":
        return { qty: true, price: false, amount: false, fees: false };
      case "SPLIT":
        return { qty: true, price: false, amount: false, fees: false }; // qty=ratio
    }
  }, [type]);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (accountId === "" || assetId === "") {
      setError("Pick an account and an asset first.");
      return;
    }
    setSubmitting(true);
    const body: TransactionCreate = {
      account_id: accountId,
      asset_id: assetId,
      type,
      trade_date: tradeDate,
      qty: qty || "0",
      price_native: price || "0",
      amount_native: amount || "0",
      fees_native: fees || "0",
      native_currency: currency,
      external_ref: externalRef.trim() || null,
      notes: notes.trim() || null,
    };
    try {
      await api.createTransaction(body);
      setQty("");
      setPrice("");
      setAmount("");
      setFees("");
      setExternalRef("");
      setNotes("");
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Create failed");
    } finally {
      setSubmitting(false);
    }
  }

  async function onDelete(id: number) {
    if (!confirm("Delete this transaction?")) return;
    try {
      await api.deleteTransaction(id);
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Delete failed");
    }
  }

  const accountById = useMemo(
    () => Object.fromEntries(accounts.map((a) => [a.id, a])),
    [accounts],
  );
  const assetById = useMemo(() => Object.fromEntries(assets.map((a) => [a.id, a])), [assets]);

  return (
    <>
      <Card>
        <CardHeader>
          <CardTitle>New transaction</CardTitle>
          <CardDescription>
            Quantities and money values use full decimal precision. Fees apply to BUY/SELL/SIP.
            Dividends/interest use the amount field. SPLIT uses qty = split ratio (e.g. 2 for 1:2).
          </CardDescription>
        </CardHeader>
        <form onSubmit={onSubmit}>
          <CardContent className="grid gap-3 md:grid-cols-6">
            <div className="md:col-span-2 space-y-1">
              <label className="text-sm font-medium">Account</label>
              <Select
                value={accountId === "" ? "" : String(accountId)}
                onChange={(e) => setAccountId(e.target.value === "" ? "" : Number(e.target.value))}
              >
                <option value="" disabled>
                  Pick an account
                </option>
                {accounts.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name} ({a.broker_type})
                  </option>
                ))}
              </Select>
            </div>
            <div className="md:col-span-2 space-y-1">
              <label className="text-sm font-medium">Asset</label>
              <Select
                value={assetId === "" ? "" : String(assetId)}
                onChange={(e) => setAssetId(e.target.value === "" ? "" : Number(e.target.value))}
              >
                <option value="" disabled>
                  Pick an asset
                </option>
                {assets.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name} {a.ticker ? `(${a.ticker})` : ""}
                  </option>
                ))}
              </Select>
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">Type</label>
              <Select value={type} onChange={(e) => setType(e.target.value as TransactionType)}>
                {TX_TYPES.map((t) => (
                  <option key={t.value} value={t.value}>
                    {t.label}
                  </option>
                ))}
              </Select>
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">Date</label>
              <Input
                type="date"
                value={tradeDate}
                onChange={(e) => setTradeDate(e.target.value)}
                required
              />
            </div>

            <div className="space-y-1">
              <label className="text-sm font-medium">Qty</label>
              <Input
                inputMode="decimal"
                value={qty}
                onChange={(e) => setQty(e.target.value)}
                disabled={!fields.qty}
                placeholder={type === "SPLIT" ? "ratio (e.g. 2)" : "0"}
              />
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">Price</label>
              <Input
                inputMode="decimal"
                value={price}
                onChange={(e) => setPrice(e.target.value)}
                disabled={!fields.price}
              />
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">Amount</label>
              <Input
                inputMode="decimal"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                disabled={!fields.amount}
              />
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">Fees</label>
              <Input
                inputMode="decimal"
                value={fees}
                onChange={(e) => setFees(e.target.value)}
                disabled={!fields.fees}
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
            <div className="space-y-1">
              <label className="text-sm font-medium">External ref</label>
              <Input
                value={externalRef}
                onChange={(e) => setExternalRef(e.target.value)}
                placeholder="optional, idempotency key"
              />
            </div>
            <div className="md:col-span-6 space-y-1">
              <label className="text-sm font-medium">Notes</label>
              <Input value={notes} onChange={(e) => setNotes(e.target.value)} />
            </div>
            {error && <p className="md:col-span-6 text-sm text-destructive">{error}</p>}
          </CardContent>
          <div className="px-6 pb-6">
            <Button type="submit" disabled={submitting}>
              {submitting ? "Saving…" : "Add transaction"}
            </Button>
          </div>
        </form>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Transactions</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex items-center gap-2">
            <label className="text-sm font-medium">Filter account:</label>
            <Select
              value={filterAccount === "" ? "" : String(filterAccount)}
              onChange={(e) =>
                setFilterAccount(e.target.value === "" ? "" : Number(e.target.value))
              }
              className="max-w-xs"
            >
              <option value="">All</option>
              {accounts.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </Select>
          </div>

          {items === null && <p className="text-sm text-muted-foreground">Loading…</p>}
          {items && items.length === 0 && (
            <p className="text-sm text-muted-foreground">No transactions.</p>
          )}
          {items && items.length > 0 && (
            <Table>
              <THead>
                <TR>
                  <TH>Date</TH>
                  <TH>Type</TH>
                  <TH>Account</TH>
                  <TH>Asset</TH>
                  <TH className="text-right">Qty</TH>
                  <TH className="text-right">Price</TH>
                  <TH className="text-right">Amount</TH>
                  <TH className="text-right">Fees</TH>
                  <TH>Ccy</TH>
                  <TH></TH>
                </TR>
              </THead>
              <TBody>
                {items.map((t) => (
                  <TR key={t.id}>
                    <TD>{t.trade_date}</TD>
                    <TD className="text-xs uppercase">{t.type}</TD>
                    <TD>{accountById[t.account_id]?.name ?? t.account_id}</TD>
                    <TD>{assetById[t.asset_id]?.name ?? t.asset_id}</TD>
                    <TD className="text-right">{t.qty}</TD>
                    <TD className="text-right">{maskValue(t.price_native, hidden)}</TD>
                    <TD className="text-right">{maskValue(t.amount_native, hidden)}</TD>
                    <TD className="text-right">{maskValue(t.fees_native, hidden)}</TD>
                    <TD>{t.native_currency}</TD>
                    <TD>
                      <Button variant="outline" onClick={() => onDelete(t.id)}>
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
