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
  type GoldForm,
  type GoldHolding,
  type GoldHoldingCreate,
} from "@/lib/api";
import { maskValue, usePrivacy } from "@/lib/privacy";

const FORMS: { value: GoldForm; label: string }[] = [
  { value: "coin", label: "Coin" },
  { value: "bar", label: "Bar" },
  { value: "biscuit", label: "Biscuit" },
  { value: "jewellery", label: "Jewellery" },
];

function todayISO(): string {
  return new Date().toISOString().slice(0, 10);
}

export default function GoldPage() {
  const { hidden } = usePrivacy();
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [items, setItems] = useState<GoldHolding[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [accountId, setAccountId] = useState<number | "">("");
  const [form, setForm] = useState<GoldForm>("coin");
  const [grams, setGrams] = useState("");
  const [purity, setPurity] = useState("0.9999");
  const [purchaseDate, setPurchaseDate] = useState(todayISO());
  const [price, setPrice] = useState("");
  const [making, setMaking] = useState("");
  const [gst, setGst] = useState("");
  const [notes, setNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [filterAccount, setFilterAccount] = useState<number | "">("");

  const goldAccounts = useMemo(
    () => accounts.filter((a) => a.broker_type === "physical_gold"),
    [accounts],
  );

  function load() {
    setItems(null);
    api
      .listGoldHoldings(filterAccount === "" ? {} : { account_id: filterAccount })
      .then(setItems)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Failed to load"));
  }

  useEffect(() => {
    api
      .listAccounts()
      .then((a) => {
        setAccounts(a);
        const g = a.filter((x) => x.broker_type === "physical_gold");
        if (g.length > 0) setAccountId(g[0].id);
      })
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : "Failed to load accounts"),
      );
  }, []);

  useEffect(() => {
    load();
  }, [filterAccount]);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (accountId === "") {
      setError("Pick a physical-gold account first (create one under Accounts).");
      return;
    }
    setSubmitting(true);
    const body: GoldHoldingCreate = {
      account_id: accountId,
      form,
      grams,
      purity,
      purchase_date: purchaseDate,
      purchase_price_inr: price,
      making_charges_inr: making || "0",
      gst_inr: gst || "0",
      notes: notes.trim() || null,
    };
    try {
      await api.createGoldHolding(body);
      setGrams("");
      setPrice("");
      setMaking("");
      setGst("");
      setNotes("");
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Create failed");
    } finally {
      setSubmitting(false);
    }
  }

  async function onDelete(id: number) {
    if (!confirm("Delete this gold holding?")) return;
    try {
      await api.deleteGoldHolding(id);
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Delete failed");
    }
  }

  const accountById = useMemo(
    () => Object.fromEntries(accounts.map((a) => [a.id, a])),
    [accounts],
  );

  return (
    <>
      <Card>
        <CardHeader>
          <CardTitle>New gold holding</CardTitle>
          <CardDescription>
            Each row is one purchase lot. All-in cost is purchase price + making charges + GST.
          </CardDescription>
        </CardHeader>
        <form onSubmit={onSubmit}>
          <CardContent className="grid gap-3 md:grid-cols-6">
            <div className="md:col-span-2 space-y-1">
              <label className="text-sm font-medium">Account</label>
              <Select
                value={accountId === "" ? "" : String(accountId)}
                onChange={(e) =>
                  setAccountId(e.target.value === "" ? "" : Number(e.target.value))
                }
              >
                <option value="" disabled>
                  {goldAccounts.length === 0
                    ? "No physical-gold accounts — create one first"
                    : "Pick"}
                </option>
                {goldAccounts.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name}
                  </option>
                ))}
              </Select>
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">Form</label>
              <Select value={form} onChange={(e) => setForm(e.target.value as GoldForm)}>
                {FORMS.map((f) => (
                  <option key={f.value} value={f.value}>
                    {f.label}
                  </option>
                ))}
              </Select>
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">Grams</label>
              <Input
                inputMode="decimal"
                value={grams}
                onChange={(e) => setGrams(e.target.value)}
                required
              />
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">Purity (0-1)</label>
              <Input
                inputMode="decimal"
                value={purity}
                onChange={(e) => setPurity(e.target.value)}
              />
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">Purchased on</label>
              <Input
                type="date"
                value={purchaseDate}
                onChange={(e) => setPurchaseDate(e.target.value)}
                required
              />
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">Price (₹)</label>
              <Input
                inputMode="decimal"
                value={price}
                onChange={(e) => setPrice(e.target.value)}
                required
              />
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">Making charges (₹)</label>
              <Input
                inputMode="decimal"
                value={making}
                onChange={(e) => setMaking(e.target.value)}
              />
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">GST (₹)</label>
              <Input
                inputMode="decimal"
                value={gst}
                onChange={(e) => setGst(e.target.value)}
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
              {submitting ? "Saving…" : "Add holding"}
            </Button>
          </div>
        </form>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Gold holdings</CardTitle>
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
              {goldAccounts.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </Select>
          </div>

          {items === null && <p className="text-sm text-muted-foreground">Loading…</p>}
          {items && items.length === 0 && (
            <p className="text-sm text-muted-foreground">No holdings.</p>
          )}
          {items && items.length > 0 && (
            <Table>
              <THead>
                <TR>
                  <TH>Date</TH>
                  <TH>Account</TH>
                  <TH>Form</TH>
                  <TH className="text-right">Grams</TH>
                  <TH className="text-right">Purity</TH>
                  <TH className="text-right">Price (₹)</TH>
                  <TH className="text-right">Making</TH>
                  <TH className="text-right">GST</TH>
                  <TH></TH>
                </TR>
              </THead>
              <TBody>
                {items.map((g) => (
                  <TR key={g.id}>
                    <TD>{g.purchase_date}</TD>
                    <TD>{accountById[g.account_id]?.name ?? g.account_id}</TD>
                    <TD className="text-xs uppercase">{g.form}</TD>
                    <TD className="text-right">{g.grams}</TD>
                    <TD className="text-right">{g.purity}</TD>
                    <TD className="text-right">{maskValue(g.purchase_price_inr, hidden)}</TD>
                    <TD className="text-right">{maskValue(g.making_charges_inr, hidden)}</TD>
                    <TD className="text-right">{maskValue(g.gst_inr, hidden)}</TD>
                    <TD>
                      <Button variant="outline" onClick={() => onDelete(g.id)}>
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
