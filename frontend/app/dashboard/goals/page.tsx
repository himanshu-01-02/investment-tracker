"use client";

import { useEffect, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { TBody, TD, TH, THead, TR, Table } from "@/components/ui/table";
import {
  ApiError,
  api,
  type AssetClass,
  type Goal,
  type GoalProgress,
} from "@/lib/api";
import { maskValue, usePrivacy } from "@/lib/privacy";

const ASSET_CLASSES: { value: AssetClass; label: string }[] = [
  { value: "equity_in", label: "Indian equity" },
  { value: "equity_us", label: "US equity" },
  { value: "etf_in", label: "Indian ETF" },
  { value: "etf_us", label: "US ETF" },
  { value: "mf_equity", label: "MF — Equity" },
  { value: "mf_debt", label: "MF — Debt" },
  { value: "mf_hybrid", label: "MF — Hybrid" },
  { value: "gold_etf", label: "Gold ETF" },
  { value: "reit", label: "REIT" },
];

function inr(n: string): string {
  const v = Number(n);
  if (!Number.isFinite(v)) return n;
  return "₹" + v.toLocaleString("en-IN", { maximumFractionDigits: 0 });
}

export default function GoalsPage() {
  const { hidden } = usePrivacy();
  const [goals, setGoals] = useState<Goal[] | null>(null);
  const [progress, setProgress] = useState<Record<number, GoalProgress>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // form state
  const [name, setName] = useState("");
  const [target, setTarget] = useState("");
  const [targetDate, setTargetDate] = useState("");
  const [filter, setFilter] = useState<AssetClass[]>([]);
  const [notes, setNotes] = useState("");

  const reload = () => {
    setError(null);
    api
      .listGoals()
      .then((g) => {
        setGoals(g);
        Promise.all(g.map((x) => api.goalProgress(x.id).catch(() => null))).then((rs) => {
          const map: Record<number, GoalProgress> = {};
          rs.forEach((p, i) => {
            if (p) map[g[i].id] = p;
          });
          setProgress(map);
        });
      })
      .catch((err) => setError(err instanceof ApiError ? err.message : "Failed to load goals"));
  };

  useEffect(reload, []);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.createGoal({
        name,
        target_amount_inr: target,
        target_date: targetDate,
        asset_class_filter: filter.length > 0 ? filter : null,
        notes: notes || null,
      });
      setName("");
      setTarget("");
      setTargetDate("");
      setFilter([]);
      setNotes("");
      reload();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Create failed");
    } finally {
      setBusy(false);
    }
  }

  async function onDelete(id: number) {
    if (!confirm("Delete this goal?")) return;
    try {
      await api.deleteGoal(id);
      reload();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Delete failed");
    }
  }

  function toggleFilter(c: AssetClass) {
    setFilter((prev) => (prev.includes(c) ? prev.filter((x) => x !== c) : [...prev, c]));
  }

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>Add a goal</CardTitle>
          <CardDescription>
            Optionally restrict progress tracking to specific asset classes.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={onSubmit} className="grid gap-3 md:grid-cols-2">
            <Input
              placeholder="Name (e.g. Retirement)"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
            <Input
              placeholder="Target amount (INR)"
              type="number"
              min="1"
              step="1"
              value={target}
              onChange={(e) => setTarget(e.target.value)}
              required
            />
            <Input
              type="date"
              value={targetDate}
              onChange={(e) => setTargetDate(e.target.value)}
              required
            />
            <Input
              placeholder="Notes (optional)"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
            />
            <div className="md:col-span-2">
              <p className="mb-1 text-sm text-muted-foreground">
                Asset class filter (none = all classes count)
              </p>
              <div className="flex flex-wrap gap-2">
                {ASSET_CLASSES.map((c) => (
                  <button
                    type="button"
                    key={c.value}
                    onClick={() => toggleFilter(c.value)}
                    className={
                      "rounded-md border px-2 py-1 text-xs " +
                      (filter.includes(c.value)
                        ? "border-primary bg-primary text-primary-foreground"
                        : "border-border bg-background text-muted-foreground hover:bg-muted")
                    }
                  >
                    {c.label}
                  </button>
                ))}
              </div>
            </div>
            <div className="md:col-span-2">
              <Button type="submit" disabled={busy}>
                {busy ? "Saving…" : "Add goal"}
              </Button>
            </div>
          </form>
          {error && <p className="mt-2 text-sm text-destructive">{error}</p>}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Your goals</CardTitle>
        </CardHeader>
        <CardContent>
          {goals === null && <p className="text-sm text-muted-foreground">Loading…</p>}
          {goals && goals.length === 0 && (
            <p className="text-sm text-muted-foreground">No goals yet. Add one above.</p>
          )}
          {goals && goals.length > 0 && (
            <Table>
              <THead>
                <TR>
                  <TH>Name</TH>
                  <TH className="text-right">Target</TH>
                  <TH>Date</TH>
                  <TH>Filter</TH>
                  <TH className="text-right">Current</TH>
                  <TH>Progress</TH>
                  <TH></TH>
                </TR>
              </THead>
              <TBody>
                {goals.map((g) => {
                  const p = progress[g.id];
                  const pctVal = p ? Number(p.progress_pct) : 0;
                  return (
                    <TR key={g.id}>
                      <TD className="font-medium">{g.name}</TD>
                      <TD className="text-right">{maskValue(inr(g.target_amount_inr), hidden)}</TD>
                      <TD>{g.target_date}</TD>
                      <TD className="text-xs">
                        {g.asset_class_filter && g.asset_class_filter.length > 0
                          ? g.asset_class_filter.join(", ")
                          : "all"}
                      </TD>
                      <TD className="text-right">{p ? maskValue(inr(p.current_value_inr), hidden) : "—"}</TD>
                      <TD className="w-48">
                        <div className="flex items-center gap-2">
                          <div className="h-2 flex-1 rounded-full bg-muted">
                            <div
                              className="h-2 rounded-full bg-primary"
                              style={{ width: `${Math.min(100, pctVal)}%` }}
                            />
                          </div>
                          <span className="w-12 text-right text-xs tabular-nums">
                            {pctVal.toFixed(0)}%
                          </span>
                        </div>
                        {p && (
                          <div className="mt-1 text-xs text-muted-foreground">
                            {p.days_remaining} days · {maskValue(inr(p.remaining_inr), hidden)} to go
                          </div>
                        )}
                      </TD>
                      <TD>
                        <Button variant="outline" onClick={() => onDelete(g.id)}>
                          Delete
                        </Button>
                      </TD>
                    </TR>
                  );
                })}
              </TBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
