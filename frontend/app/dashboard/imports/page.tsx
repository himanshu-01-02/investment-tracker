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
  type MfcentralManualEntry,
  type RemindersResponse,
} from "@/lib/api";

type ImporterKind = "zerodha" | "zerodha_dividends" | "vested" | "cas" | "mfcentral";

const PDF_KINDS = new Set<ImporterKind>(["cas", "mfcentral"]);

function isPdfKind(k: ImporterKind): boolean {
  return PDF_KINDS.has(k);
}

const KIND_ACCEPT: Partial<Record<ImporterKind, string>> = {
  zerodha_dividends:
    ".xlsx,.csv,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
};

const KIND_LABELS: Record<ImporterKind, string> = {
  zerodha: "Zerodha tradebook (CSV)",
  zerodha_dividends: "Zerodha dividends (Tax P&L XLSX or CSV)",
  vested: "Vested trades & dividends (CSV)",
  cas: "CAMS / KFin Detailed CAS (PDF, full history)",
  mfcentral: "MF Central CAS Summary (PDF, SoA snapshot)",
};

const KIND_BROKER_TYPES: Record<ImporterKind, Account["broker_type"][]> = {
  zerodha: ["zerodha_demat", "zerodha_coin"],
  zerodha_dividends: ["zerodha_demat"],
  vested: ["vested"],
  cas: [],
  mfcentral: [],
};

const KIND_HELP: Record<ImporterKind, string> = {
  zerodha:
    "Export from Kite Console → Reports → Tradebook → CSV. Idempotent: safe to re-upload.",
  zerodha_dividends:
    "Kite Console → Reports → Tax P&L → pick the financial year → Download (XLSX). The Equity Dividends sheet is imported; amounts are before TDS. Upload one file per year; safe to re-upload.",
  vested:
    "Export trades CSV from the Vested web app. Buy/Sell rows and Dividend rows are imported; dividend-tax rows are skipped. Idempotent on Trade ID.",
  cas:
    "CAMS / KFintech Detailed CAS PDF (password usually your PAN). Contains full transaction history; safe to re-upload — dedupes per row.",
  mfcentral:
    "MF Central Consolidated Account Summary PDF (SoA Holdings only). Snapshot import: each upload REPLACES prior MF Central imports so cost basis stays accurate.",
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
    if (isPdfKind(kind)) return [] as Account[];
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
    if (!isPdfKind(kind) && accountId === "") {
      setError("Pick an account first.");
      return;
    }
    const file = fileRef.current?.files?.[0];
    if (!file) {
      setError(
        isPdfKind(kind)
          ? "Choose a PDF to upload."
          : kind === "zerodha_dividends"
            ? "Choose an XLSX or CSV file to upload."
            : "Choose a CSV file to upload.",
      );
      return;
    }
    setSubmitting(true);
    try {
      let result: ImportResult;
      if (kind === "zerodha") {
        result = await api.importZerodha(accountId as number, file);
      } else if (kind === "zerodha_dividends") {
        result = await api.importZerodhaDividends(accountId as number, file);
      } else if (kind === "vested") {
        result = await api.importVested(accountId as number, file);
      } else if (kind === "mfcentral") {
        result = await api.importMfcentral(password, file);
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
            {!isPdfKind(kind) ? (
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
                  placeholder={kind === "cas" ? "PAN (if applicable)" : "Password (if encrypted)"}
                />
              </div>
            )}
            <div className="space-y-1">
              <label className="text-sm font-medium">File</label>
              <input
                ref={fileRef}
                type="file"
                accept={
                  isPdfKind(kind) ? ".pdf,application/pdf" : (KIND_ACCEPT[kind] ?? ".csv,text/csv")
                }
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
            {lastResult && !lastResult.duplicate && (lastResult.summary.warnings?.length ?? 0) > 0 && (
              <ul className="md:col-span-3 list-disc pl-5 text-xs text-muted-foreground">
                {lastResult.summary.warnings!.map((w, i) => (
                  <li key={i}>{w}</li>
                ))}
              </ul>
            )}
          </CardContent>
          <div className="px-6 pb-6">
            <Button type="submit" disabled={submitting || (!isPdfKind(kind) && eligibleAccounts.length === 0)}>
              {submitting ? "Importing…" : "Import"}
            </Button>
          </div>
        </form>
      </Card>

      <MfcentralManualCard
        onImported={() => {
          loadImports();
          loadReminders();
        }}
      />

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
                        <span className="text-xs text-emerald-400">active</span>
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

// --- MF Central manual entry ---------------------------------------------
//
// Fallback for users whose MF Central Summary PDF can't be parsed (rendered
// from PNG, scanned, or with a layout we don't yet recognise). Mirrors the
// columns of the SoA Holdings table verbatim so users can transcribe values
// straight from the on-screen statement. Server-side it's identical to a PDF
// import: same source tag, same snapshot-replace semantics.

type ManualRow = MfcentralManualEntry & { _key: number };

function emptyRow(seed: number): ManualRow {
  return {
    _key: seed,
    folio: "",
    scheme: "",
    invested: "",
    units: "",
    nav: "",
    nav_date: "",
    isin: "",
    scheme_code: "",
  };
}

function MfcentralManualCard({ onImported }: { onImported: () => void }) {
  const today = new Date().toISOString().slice(0, 10);
  const [open, setOpen] = useState(false);
  const [asOf, setAsOf] = useState<string>(today);
  const [rows, setRows] = useState<ManualRow[]>([emptyRow(0)]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const seedRef = useRef(1);

  function update(idx: number, patch: Partial<MfcentralManualEntry>) {
    setRows((rs) => rs.map((r, i) => (i === idx ? { ...r, ...patch } : r)));
  }
  function addRow() {
    setRows((rs) => [...rs, emptyRow(seedRef.current++)]);
  }
  function removeRow(idx: number) {
    setRows((rs) => (rs.length === 1 ? rs : rs.filter((_, i) => i !== idx)));
  }

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setResult(null);
    const cleaned = rows
      .map((r) => ({
        folio: r.folio.trim(),
        scheme: r.scheme.trim(),
        invested: r.invested.replace(/,/g, "").trim(),
        units: r.units.replace(/,/g, "").trim(),
        nav: r.nav.replace(/,/g, "").trim(),
        nav_date: r.nav_date,
        isin: (r.isin ?? "").trim().toUpperCase() || null,
        scheme_code: (r.scheme_code ?? "").trim() || null,
      }))
      .filter((r) => r.folio || r.scheme || r.invested || r.units);
    if (cleaned.length === 0) {
      setError("Add at least one row.");
      return;
    }
    for (const [i, r] of cleaned.entries()) {
      if (!r.folio || !r.scheme || !r.invested || !r.units || !r.nav || !r.nav_date) {
        setError(`Row ${i + 1}: all fields are required.`);
        return;
      }
    }
    setSubmitting(true);
    try {
      const resp = await api.importMfcentralManual({
        as_of: asOf || undefined,
        entries: cleaned,
      });
      setResult(resp);
      if (!resp.duplicate) {
        // Reset to a fresh empty row on success.
        setRows([emptyRow(seedRef.current++)]);
      }
      onImported();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Manual import failed");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Add MF holdings manually</CardTitle>
        <CardDescription>
          Use this when the MF Central PDF parser can&apos;t read your statement.
          Enter values exactly as they appear in the SoA Holdings table.
          Submitting <span className="font-medium">replaces</span> any prior MF
          Central snapshot import.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {!open ? (
          <Button variant="outline" onClick={() => setOpen(true)}>
            Open manual entry form
          </Button>
        ) : (
          <form onSubmit={onSubmit} className="space-y-3">
            <div className="grid gap-3 md:grid-cols-3">
              <div className="space-y-1">
                <label className="text-sm font-medium">As-on date</label>
                <input
                  type="date"
                  value={asOf}
                  onChange={(e) => setAsOf(e.target.value)}
                  className="block w-full rounded-md border bg-transparent px-3 py-2 text-sm"
                />
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b text-left text-xs uppercase text-muted-foreground">
                    <th className="px-2 py-1">Folio</th>
                    <th className="px-2 py-1">Scheme</th>
                    <th className="px-2 py-1 text-right">Invested (₹)</th>
                    <th className="px-2 py-1 text-right">Units</th>
                    <th className="px-2 py-1 text-right">NAV</th>
                    <th className="px-2 py-1">NAV date</th>
                    <th className="px-2 py-1" title="Optional. Paste from AMFI if the auto-match misses.">ISIN</th>
                    <th className="px-2 py-1" title="Optional. AMFI scheme code.">Code</th>
                    <th className="px-2 py-1"></th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row, i) => (
                    <tr key={row._key} className="border-b align-top">
                      <td className="px-1 py-1">
                        <input
                          value={row.folio}
                          onChange={(e) => update(i, { folio: e.target.value })}
                          className="w-32 rounded-md border bg-transparent px-2 py-1 text-sm"
                          placeholder="29407409"
                        />
                      </td>
                      <td className="px-1 py-1">
                        <input
                          value={row.scheme}
                          onChange={(e) => update(i, { scheme: e.target.value })}
                          className="w-full min-w-[18rem] rounded-md border bg-transparent px-2 py-1 text-sm"
                          placeholder="ICICI Prudential ... Growth"
                        />
                      </td>
                      <td className="px-1 py-1 text-right">
                        <input
                          inputMode="decimal"
                          value={row.invested}
                          onChange={(e) => update(i, { invested: e.target.value })}
                          className="w-28 rounded-md border bg-transparent px-2 py-1 text-right text-sm"
                          placeholder="50000.00"
                        />
                      </td>
                      <td className="px-1 py-1 text-right">
                        <input
                          inputMode="decimal"
                          value={row.units}
                          onChange={(e) => update(i, { units: e.target.value })}
                          className="w-28 rounded-md border bg-transparent px-2 py-1 text-right text-sm"
                          placeholder="3044.915"
                        />
                      </td>
                      <td className="px-1 py-1 text-right">
                        <input
                          inputMode="decimal"
                          value={row.nav}
                          onChange={(e) => update(i, { nav: e.target.value })}
                          className="w-24 rounded-md border bg-transparent px-2 py-1 text-right text-sm"
                          placeholder="24.22"
                        />
                      </td>
                      <td className="px-1 py-1">
                        <input
                          type="date"
                          value={row.nav_date}
                          onChange={(e) => update(i, { nav_date: e.target.value })}
                          className="rounded-md border bg-transparent px-2 py-1 text-sm"
                        />
                      </td>
                      <td className="px-1 py-1">
                        <input
                          value={row.isin ?? ""}
                          onChange={(e) => update(i, { isin: e.target.value })}
                          className="w-28 rounded-md border bg-transparent px-2 py-1 text-sm uppercase"
                          placeholder="INF…"
                          maxLength={20}
                        />
                      </td>
                      <td className="px-1 py-1">
                        <input
                          inputMode="numeric"
                          value={row.scheme_code ?? ""}
                          onChange={(e) => update(i, { scheme_code: e.target.value })}
                          className="w-20 rounded-md border bg-transparent px-2 py-1 text-sm"
                          placeholder="123456"
                          maxLength={16}
                        />
                      </td>
                      <td className="px-1 py-1 text-center">
                        <button
                          type="button"
                          onClick={() => removeRow(i)}
                          disabled={rows.length === 1}
                          className="text-xs text-muted-foreground hover:text-destructive disabled:opacity-30"
                          aria-label={`Remove row ${i + 1}`}
                        >
                          ✕
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button type="button" variant="outline" onClick={addRow}>
                + Add row
              </Button>
              <Button type="submit" disabled={submitting}>
                {submitting ? "Saving…" : "Save holdings"}
              </Button>
              <Button type="button" variant="outline" onClick={() => setOpen(false)}>
                Cancel
              </Button>
            </div>
            {error && <p className="text-sm text-destructive">{error}</p>}
            {result && (
              <p className="text-sm">
                {result.duplicate ? (
                  <span className="text-muted-foreground">
                    Identical entries already saved on {new Date(result.created_at).toLocaleString()}.
                  </span>
                ) : (
                  <span>
                    Saved <span className="font-medium">{result.summary.transactions_created}</span>{" "}
                    holdings, {result.summary.assets_created} new assets.
                  </span>
                )}
              </p>
            )}
          </form>
        )}
      </CardContent>
    </Card>
  );
}
