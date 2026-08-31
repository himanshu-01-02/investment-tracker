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
  type PpfEntry,
  type PpfEntryCreate,
  type PpfEntryKind,
} from "@/lib/api";
import { maskValue, usePrivacy } from "@/lib/privacy";

function todayISO(): string {
  return new Date().toISOString().slice(0, 10);
}

export default function PpfPage() {
  const { hidden } = usePrivacy();
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [items, setItems] = useState<PpfEntry[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [accountId, setAccountId] = useState<number | "">("");
  const [entryDate, setEntryDate] = useState(todayISO());
  const [kind, setKind] = useState<PpfEntryKind>("DEPOSIT");
  const [amount, setAmount] = useState("");
  const [fy, setFy] = useState("");
  const [notes, setNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [filterAccount, setFilterAccount] = useState<number | "">("");

  const ppfAccounts = useMemo(
    () => accounts.filter((a) => a.broker_type === "ppf"),
    [accounts],
  );

  function load() {
    setItems(null);
    api
      .listPpfEntries(filterAccount === "" ? {} : { account_id: filterAccount })
      .then(setItems)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Failed to load"));
  }

  useEffect(() => {
    api
      .listAccounts()
      .then((a) => {
        setAccounts(a);
        const ppf = a.filter((x) => x.broker_type === "ppf");
        if (ppf.length > 0) setAccountId(ppf[0].id);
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
      setError("Pick a PPF account first (create one under Accounts).");
      return;
    }
    setSubmitting(true);
    const body: PpfEntryCreate = {
      account_id: accountId,
      entry_date: entryDate,
      kind,
      amount,
      fy: fy.trim() || null,
      notes: notes.trim() || null,
    };
    try {
      await api.createPpfEntry(body);
      setAmount("");
      setFy("");
      setNotes("");
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Create failed");
    } finally {
      setSubmitting(false);
    }
  }

  async function onDelete(id: number) {
    if (!confirm("Delete this PPF entry?")) return;
    try {
      await api.deletePpfEntry(id);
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
          <CardTitle>New PPF entry</CardTitle>
          <CardDescription>
            Track deposits and credited interest. FY auto-derives from the date if left blank
            (Indian FY runs Apr 1 – Mar 31).
          </CardDescription>
        </CardHeader>
        <form onSubmit={onSubmit}>
          <CardContent className="grid gap-3 md:grid-cols-5">
            <div className="md:col-span-2 space-y-1">
              <label className="text-sm font-medium">PPF account</label>
              <Select
                value={accountId === "" ? "" : String(accountId)}
                onChange={(e) =>
                  setAccountId(e.target.value === "" ? "" : Number(e.target.value))
                }
              >
                <option value="" disabled>
                  {ppfAccounts.length === 0 ? "No PPF accounts — create one first" : "Pick"}
                </option>
                {ppfAccounts.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name}
                  </option>
                ))}
              </Select>
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">Date</label>
              <Input
                type="date"
                value={entryDate}
                onChange={(e) => setEntryDate(e.target.value)}
                required
              />
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">Kind</label>
              <Select value={kind} onChange={(e) => setKind(e.target.value as PpfEntryKind)}>
                <option value="DEPOSIT">Deposit</option>
                <option value="INTEREST">Interest credit</option>
              </Select>
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">Amount (₹)</label>
              <Input
                inputMode="decimal"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                required
              />
            </div>
            <div className="space-y-1">
              <label className="text-sm font-medium">FY (optional)</label>
              <Input
                value={fy}
                placeholder="e.g. 2025-26"
                onChange={(e) => setFy(e.target.value)}
              />
            </div>
            <div className="md:col-span-4 space-y-1">
              <label className="text-sm font-medium">Notes</label>
              <Input value={notes} onChange={(e) => setNotes(e.target.value)} />
            </div>
            {error && <p className="md:col-span-5 text-sm text-destructive">{error}</p>}
          </CardContent>
          <div className="px-6 pb-6">
            <Button type="submit" disabled={submitting}>
              {submitting ? "Saving…" : "Add entry"}
            </Button>
          </div>
        </form>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>PPF entries</CardTitle>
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
              {ppfAccounts.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </Select>
          </div>

          {items === null && <p className="text-sm text-muted-foreground">Loading…</p>}
          {items && items.length === 0 && (
            <p className="text-sm text-muted-foreground">No entries.</p>
          )}
          {items && items.length > 0 && (
            <Table>
              <THead>
                <TR>
                  <TH>Date</TH>
                  <TH>Account</TH>
                  <TH>Kind</TH>
                  <TH className="text-right">Amount (₹)</TH>
                  <TH>FY</TH>
                  <TH>Notes</TH>
                  <TH></TH>
                </TR>
              </THead>
              <TBody>
                {items.map((p) => (
                  <TR key={p.id}>
                    <TD>{p.entry_date}</TD>
                    <TD>{accountById[p.account_id]?.name ?? p.account_id}</TD>
                    <TD className="text-xs uppercase">{p.kind}</TD>
                    <TD className="text-right">{maskValue(p.amount, hidden)}</TD>
                    <TD>{p.fy}</TD>
                    <TD className="text-muted-foreground">{p.notes ?? ""}</TD>
                    <TD>
                      <Button variant="outline" onClick={() => onDelete(p.id)}>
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
