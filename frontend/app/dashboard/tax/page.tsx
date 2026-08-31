"use client";

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { TBody, TD, TH, THead, TR, Table } from "@/components/ui/table";
import { ApiError, api, type CGainReport } from "@/lib/api";
import { maskValue, usePrivacy } from "@/lib/privacy";

function inr(n: string): string {
  const v = Number(n);
  if (!Number.isFinite(v)) return n;
  return "₹" + v.toLocaleString("en-IN", { maximumFractionDigits: 2 });
}

function currentFy(): string {
  const d = new Date();
  const y = d.getFullYear();
  // Indian FY runs Apr–Mar.
  if (d.getMonth() >= 3) {
    return `${y}-${String((y + 1) % 100).padStart(2, "0")}`;
  }
  return `${y - 1}-${String(y % 100).padStart(2, "0")}`;
}

export default function TaxPage() {
  const { hidden } = usePrivacy();
  const [fy, setFy] = useState(currentFy());
  const [report, setReport] = useState<CGainReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  function load(targetFy: string) {
    setLoading(true);
    setError(null);
    api
      .cgains(targetFy || undefined)
      .then(setReport)
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : "Failed to load capital gains"),
      )
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    load(fy);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const stcg = report?.rows.filter((r) => r.bucket === "STCG") ?? [];
  const ltcg = report?.rows.filter((r) => r.bucket === "LTCG") ?? [];

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>Capital gains</CardTitle>
          <CardDescription>
            FIFO-matched realized gains. Equity {"<"} 365 days = STCG; debt-like {"<"} 1095 days =
            STCG; otherwise LTCG.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="flex flex-wrap items-end gap-2">
            <div className="space-y-1">
              <label className="text-sm font-medium">FY</label>
              <Input
                placeholder="2024-25"
                value={fy}
                onChange={(e) => setFy(e.target.value)}
                pattern="\d{4}-\d{2}"
                className="w-32"
              />
            </div>
            <Button onClick={() => load(fy)} disabled={loading}>
              {loading ? "Loading…" : "Compute"}
            </Button>
            <Button
              variant="outline"
              onClick={() => {
                setFy("");
                load("");
              }}
              disabled={loading}
            >
              All FYs
            </Button>
          </div>
          {error && <p className="mt-2 text-sm text-destructive">{error}</p>}
        </CardContent>
      </Card>

      {report && (
        <div className="grid gap-3 md:grid-cols-2">
          <Card>
            <CardHeader className="pb-2">
              <CardDescription>STCG total ({report.fy})</CardDescription>
              <CardTitle className="text-2xl">{maskValue(inr(report.stcg_total), hidden)}</CardTitle>
            </CardHeader>
          </Card>
          <Card>
            <CardHeader className="pb-2">
              <CardDescription>LTCG total ({report.fy})</CardDescription>
              <CardTitle className="text-2xl">{maskValue(inr(report.ltcg_total), hidden)}</CardTitle>
            </CardHeader>
          </Card>
        </div>
      )}

      {report && (
        <>
          <CGainTable title="Short-term capital gains" rows={stcg} hidden={hidden} />
          <CGainTable title="Long-term capital gains" rows={ltcg} hidden={hidden} />
        </>
      )}
    </div>
  );
}

function CGainTable({ title, rows, hidden }: { title: string; rows: CGainReport["rows"]; hidden: boolean }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent>
        {rows.length === 0 ? (
          <p className="text-sm text-muted-foreground">No fills in this bucket.</p>
        ) : (
          <Table>
            <THead>
              <TR>
                <TH>Asset</TH>
                <TH>Sale</TH>
                <TH>Bought</TH>
                <TH className="text-right">Days</TH>
                <TH className="text-right">Qty</TH>
                <TH className="text-right">Cost</TH>
                <TH className="text-right">Proceeds</TH>
                <TH className="text-right">Gain</TH>
              </TR>
            </THead>
            <TBody>
              {rows.map((r, i) => (
                <TR key={i}>
                  <TD>
                    <div className="font-medium">{r.asset_name}</div>
                    <div className="text-xs text-muted-foreground">
                      {r.ticker ?? ""} · {r.asset_class}
                    </div>
                  </TD>
                  <TD>{r.sale_date}</TD>
                  <TD>{r.purchase_date}</TD>
                  <TD className="text-right">{r.holding_days}</TD>
                  <TD className="text-right">{r.qty}</TD>
                  <TD className="text-right">{maskValue(inr(r.cost_basis), hidden)}</TD>
                  <TD className="text-right">{maskValue(inr(r.proceeds), hidden)}</TD>
                  <TD className="text-right font-medium">{maskValue(inr(r.gain), hidden)}</TD>
                </TR>
              ))}
            </TBody>
          </Table>
        )}
      </CardContent>
    </Card>
  );
}
