"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/select";
import { TBody, TD, TH, THead, TR, Table } from "@/components/ui/table";
import {
  ApiError,
  api,
  type Account,
  type ImportListItem,
  type ImportResult,
  type RemindersResponse,
} from "@/lib/api";

type ImporterKind = "zerodha" | "vested" | "cas";

const KIND_LABELS: Record<ImporterKind, string> = {
  zerodha: "Zerodha tradebook (CSV)",
  vested: "Vested trades (CSV)",
  cas: "CAMS / KFin / MF Central CAS (PDF)",
};

const KIND_BROKER_TYPES: Record<ImporterKind, Account["broker_type"][]> = {
  zerodha: ["zerodha_demat", "zerodha_coin"],
  vested: ["vested"],
  cas: [],
};

const KIND_HELP: Record<ImporterKind, string> = {
  zerodha:
    "Export from Kite Console → Reports → Tradebook → CSV. Idempotent: safe to re-upload.",
  vested:
    "Export trades CSV from the Vested web app. Idempotent on Trade ID.",
  cas:
    "Upload a CAMS, KFintech or MF Central Detailed CAS PDF (password usually your PAN, optional). Creates one account per AMC/folio.",
};

function fmtDate(iso: string): string {
  return new Date(iso).toLocaleString();
}

export default function ImportsPage() {
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [imports, setImports] = useState<ImportListItem[] | null>(null);
  const [reminders, setReminders] = useState<RemindersResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [kind, setKind] = useState<ImporterKind>("zerodha");
  const [accountId, setAccountId] = useState<number | "">("");
  const [password, setPassword] = useState<string>("");
  const [submitting, setSubmitting] = useState(false);
  const [lastResult, setLastResult] = useState<ImportResult | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);

  function loadImports() {
    setImports(null);
    api
      .listImports()
      .then(setImports)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Failed to load imports"));
  }

  function loadReminders() {
    api
      .reminders()
      .then(setReminders)
      .catch(() => undefined);
  }

  useEffect(() => {
    api
      .listAccounts()
      .then(setAccounts)
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : "Failed to load accounts"),
      );
    loadImports();
    loadReminders();
  }, []);

  const eligibleAccounts = useMemo(() => {
    if (kind === "cas") return [] as Account[];
    return accounts.filter((a) => KIND_BROKER_TYPES[kind].includes(a.broker_type));
  }, [accounts, kind]);

  // Keep account selection consistent with the chosen importer kind.
  useEffect(() => {
    if (eligibleAccounts.length === 0) {
      setAccountId("");
    } else if (!eligibleAccounts.some((a) => a.id === accountId)) {
      setAccountId(eligibleAccounts[0].id);
    }
  }, [eligibleAccounts]); // eslint-disable-line react-hooks/exhaustive-deps

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLastResult(null);
    if (kind !== "cas" && accountId === "") {
      setError("Pick an account first.");
      return;
    }
    const file = fileRef.current?.files?.[0];
    if (!file) {
      setError(kind === "cas" ? "Choose a PDF to upload." : "Choose a CSV file to upload.");
      return;
    }
    setSubmitting(true);
    try {
      let result: ImportResult;
      if (kind === "zerodha") {
        result = await api.importZerodha(accountId as number, file);
      } else if (kind === "vested") {
        result = await api.importVested(accountId as number, file);
      } else {
        // CAS PDF: requires password form field, no account selection
        result = await api.importCas(password, file);
      }
      setLastResult(result);
      if (fileRef.current) fileRef.current.value = "";
      loadImports();
      loadReminders();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Import failed");
    } finally {
      setSubmitting(false);
    }
  }

  async function onRevert(id: number) {
    if (
      !confirm("Revert this import? All transactions created by it will be deleted.")
    )
      return;
    try {
      await api.revertImport(id);
      loadImports();
      loadReminders();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Revert failed");
    }
  }

  return (
    <>
      {reminders && reminders.overdue.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Overdue accounts</CardTitle>
            <CardDescription>
              These accounts have not received an import in the last {reminders.threshold_days}{" "}
              days.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="space-y-1 text-sm">
              {reminders.overdue.map((o) => (
                <li key={o.account_id}>
                  <span className="font-medium">{o.name}</span>{" "}
                  <span className="text-xs uppercase text-muted-foreground">
                    {o.broker_type}
                  </span>{" "}
                  —{" "}
                  {o.last_imported_at
                    ? `last import ${o.days_since}d ago`
                    : "never imported"}
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Upload statement</CardTitle>
          <CardDescription>{KIND_HELP[kind]}</CardDescription>
        </CardHeader>
        <form onSubmit={onSubmit}>
          <CardContent className="grid gap-3 md:grid-cols-3">
            <div className="space-y-1">
              <label className="text-sm font-medium">Source</label>
              <Select value={kind} onChange={(e) => setKind(e.target.value as ImporterKind)}>
                {(Object.keys(KIND_LABELS) as ImporterKind[]).map((k) => (
                  <option key={k} value={k}>
                    {KIND_LABELS[k]}
                  </option>
                ))}
              </Select>
            </div>
            {kind !== "cas" ? (
              <div className="space-y-1">
                <label className="text-sm font-medium">Account</label>
                <Select
                  value={accountId === "" ? "" : String(accountId)}
                  onChange={(e) =>
                    setAccountId(e.target.value === "" ? "" : Number(e.target.value))
                  }
                >
                  <option value="" disabled>
                    {eligibleAccounts.length === 0
                      ? "No matching accounts — create one first"
                      : "Pick"}
                  </option>
                  {eligibleAccounts.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name} ({a.broker_type})
                    </option>
                  ))}
                </Select>
              </div>
            ) : (
              <div className="space-y-1">
                <label className="text-sm font-medium">PDF password (optional)</label>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="block w-full rounded-md border bg-transparent px-3 py-2 text-sm"
                  placeholder="PAN (if applicable)"
                />
              </div>
            )}
            <div className="space-y-1">
              <label className="text-sm font-medium">File</label>
              <input
                ref={fileRef}
                type="file"
                accept={kind === "cas" ? ".pdf,application/pdf" : ".csv,text/csv"}
                className="block w-full text-sm file:mr-3 file:rounded-md file:border-0 file:bg-primary file:px-3 file:py-2 file:text-sm file:text-primary-foreground hover:file:bg-primary/90"
              />
            </div>
            {error && <p className="md:col-span-3 text-sm text-destructive">{error}</p>}
            {lastResult && (
              <p className="md:col-span-3 text-sm">
                {lastResult.duplicate ? (
                  <span className="text-muted-foreground">
                    File already imported on {fmtDate(lastResult.created_at)}. No changes.
                  </span>
                ) : (
                  <span>
                    Imported{" "}
                    <span className="font-medium">
                      {lastResult.summary.transactions_created}
                    </span>{" "}
                    transactions ({lastResult.summary.transactions_skipped} skipped),{" "}
                    {lastResult.summary.assets_created} new assets created.
                  </span>
                )}
              </p>
            )}
          </CardContent>
          <div className="px-6 pb-6">
            <Button type="submit" disabled={submitting || (kind !== "cas" && eligibleAccounts.length === 0)}>
              {submitting ? "Importing…" : "Import"}
            </Button>
          </div>
        </form>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Past imports</CardTitle>
        </CardHeader>
        <CardContent>
          {imports === null && <p className="text-sm text-muted-foreground">Loading…</p>}
          {imports && imports.length === 0 && (
            <p className="text-sm text-muted-foreground">No imports yet.</p>
          )}
          {imports && imports.length > 0 && (
            <Table>
              <THead>
                <TR>
                  <TH>ID</TH>
                  <TH>When</TH>
                  <TH>Source</TH>
                  <TH className="text-right">Created</TH>
                  <TH className="text-right">Skipped</TH>
                  <TH className="text-right">Assets+</TH>
                  <TH>Status</TH>
                  <TH></TH>
                </TR>
              </THead>
              <TBody>
                {imports.map((imp) => (
                  <TR key={imp.id}>
                    <TD>{imp.id}</TD>
                    <TD>{fmtDate(imp.created_at)}</TD>
                    <TD className="text-xs uppercase">{imp.source}</TD>
                    <TD className="text-right">{imp.summary?.transactions_created ?? "—"}</TD>
                    <TD className="text-right">{imp.summary?.transactions_skipped ?? "—"}</TD>
                    <TD className="text-right">{imp.summary?.assets_created ?? "—"}</TD>
                    <TD>
                      {imp.reverted_at ? (
                        <span className="text-xs text-muted-foreground">
                          reverted {fmtDate(imp.reverted_at)}
                        </span>
                      ) : (
                        <span className="text-xs text-emerald-600">active</span>
                      )}
                    </TD>
                    <TD>
                      {!imp.reverted_at && (
                        <Button variant="outline" onClick={() => onRevert(imp.id)}>
                          Revert
                        </Button>
                      )}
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
