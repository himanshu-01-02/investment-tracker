"use client";

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { TBody, TD, TH, THead, TR, Table } from "@/components/ui/table";
import {
  ApiError,
  api,
  type Account,
  type AccountCreate,
  type BrokerType,
  type Currency,
} from "@/lib/api";

const BROKERS: { value: BrokerType; label: string }[] = [
  { value: "zerodha_demat", label: "Zerodha Demat (stocks/ETFs)" },
  { value: "zerodha_coin", label: "Zerodha Coin (MFs)" },
  { value: "external_mf", label: "External MF (CAS)" },
  { value: "ppf", label: "PPF" },
  { value: "physical_gold", label: "Physical gold" },
  { value: "vested", label: "Vested (US stocks)" },
  { value: "other", label: "Other" },
];

export default function AccountsPage() {
  const [items, setItems] = useState<Account[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [brokerType, setBrokerType] = useState<BrokerType>("zerodha_demat");
  const [currency, setCurrency] = useState<Currency>("INR");
  const [notes, setNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);

  function load() {
    setItems(null);
    api
      .listAccounts()
      .then(setItems)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Failed to load"));
  }

  useEffect(load, []);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    const body: AccountCreate = {
      name: name.trim(),
      broker_type: brokerType,
      currency,
      notes: notes.trim() || null,
    };
    try {
      await api.createAccount(body);
      setName("");
      setNotes("");
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Create failed");
    } finally {
      setSubmitting(false);
    }
  }

  async function onDelete(id: number) {
    if (!confirm("Delete this account? Linked transactions/entries will block deletion.")) return;
    try {
      await api.deleteAccount(id);
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Delete failed");
    }
  }

  return (
    <>
      <Card>
        <CardHeader>
          <CardTitle>New account</CardTitle>
          <CardDescription>
            Choose the type carefully — PPF entries and gold holdings can only be added to
            ppf/physical_gold accounts.
          </CardDescription>
        </CardHeader>
        <form onSubmit={onSubmit}>
          <CardContent className="grid gap-3 md:grid-cols-4">
            <div className="md:col-span-2 space-y-1">
              <label className="text-sm font-medium">Name</label>
              <Input value={name} onChange={(e) => setName(e.target.value)} required />
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">Type</label>
              <Select
                value={brokerType}
                onChange={(e) => setBrokerType(e.target.value as BrokerType)}
              >
                {BROKERS.map((b) => (
                  <option key={b.value} value={b.value}>
                    {b.label}
                  </option>
                ))}
              </Select>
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
            <div className="md:col-span-4 space-y-1">
              <label className="text-sm font-medium">Notes</label>
              <Input value={notes} onChange={(e) => setNotes(e.target.value)} />
            </div>
            {error && (
              <p className="md:col-span-4 text-sm text-destructive">{error}</p>
            )}
          </CardContent>
          <div className="px-6 pb-6">
            <Button type="submit" disabled={submitting}>
              {submitting ? "Creating…" : "Create account"}
            </Button>
          </div>
        </form>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Your accounts</CardTitle>
        </CardHeader>
        <CardContent>
          {items === null && <p className="text-sm text-muted-foreground">Loading…</p>}
          {items && items.length === 0 && (
            <p className="text-sm text-muted-foreground">No accounts yet.</p>
          )}
          {items && items.length > 0 && (
            <Table>
              <THead>
                <TR>
                  <TH>ID</TH>
                  <TH>Name</TH>
                  <TH>Type</TH>
                  <TH>Currency</TH>
                  <TH>Notes</TH>
                  <TH></TH>
                </TR>
              </THead>
              <TBody>
                {items.map((a) => (
                  <TR key={a.id}>
                    <TD>{a.id}</TD>
                    <TD className="font-medium">{a.name}</TD>
                    <TD className="text-xs uppercase text-muted-foreground">{a.broker_type}</TD>
                    <TD>{a.currency}</TD>
                    <TD className="text-muted-foreground">{a.notes ?? ""}</TD>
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
