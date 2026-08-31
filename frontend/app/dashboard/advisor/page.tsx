"use client";

import { useEffect, useState, type FormEvent } from "react";
import { AlertTriangle, Bot, Loader2, Sparkles } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  ApiError,
  api,
  type AdvisorConfig,
  type AdvisorFinding,
  type AdvisorIntent,
  type AdvisorProfile,
  type AdvisorResponse,
  type AdvisorVerdict,
} from "@/lib/api";

type IntentDef = {
  key: AdvisorIntent;
  title: string;
  description: string;
  defaultQuestion: string;
  requiresNews: boolean;
  needsProfile?: boolean;
};

const INTENTS: IntentDef[] = [
  {
    key: "bad_investment_review",
    title: "Bad investment review",
    description: "Which of my holdings are dragging the portfolio down?",
    defaultQuestion:
      "Which of my investments are underperforming and not worth keeping? Be specific about which to review, trim, or exit and explain why.",
    requiresNews: false,
  },
  {
    key: "allocation_advice",
    title: "Allocation guidance",
    description: "How should I rebalance across equity / debt / gold / PPF?",
    defaultQuestion:
      "Given my current allocation, how should I move forward with future SIPs and rebalancing?",
    requiresNews: false,
    needsProfile: true,
  },
  {
    key: "market_movers",
    title: "Today's market movers",
    description: "What's driving each industry right now?",
    defaultQuestion:
      "What are the latest market movements today, and which industries are being driven by what?",
    requiresNews: true,
  },
  {
    key: "next_surge_ideas",
    title: "Next-surge themes",
    description: "Which sectors could outperform next quarter?",
    defaultQuestion:
      "Which industries could surge next, and what broad themes look promising to research?",
    requiresNews: true,
  },
];

const VERDICT_STYLES: Record<AdvisorVerdict, string> = {
  KEEP: "border-emerald-500/40 bg-emerald-500/10 text-emerald-200",
  REVIEW: "border-amber-500/40 bg-amber-500/10 text-amber-200",
  TRIM: "border-orange-500/40 bg-orange-500/10 text-orange-200",
  EXIT_CANDIDATE: "border-red-500/40 bg-red-500/10 text-red-200",
  INFO: "border-slate-500/40 bg-slate-500/10 text-slate-200",
};

export default function AdvisorPage() {
  const [config, setConfig] = useState<AdvisorConfig | null>(null);
  const [configError, setConfigError] = useState<string | null>(null);
  const [intent, setIntent] = useState<AdvisorIntent>("bad_investment_review");
  const [question, setQuestion] = useState<string>(INTENTS[0].defaultQuestion);
  const [profile, setProfile] = useState<AdvisorProfile>({
    age: null,
    investment_horizon_years: null,
    risk_tolerance: null,
    monthly_sip_capacity_inr: null,
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [response, setResponse] = useState<AdvisorResponse | null>(null);

  useEffect(() => {
    api
      .advisorConfig()
      .then(setConfig)
      .catch((err) => setConfigError(err instanceof ApiError ? err.message : "Failed to load config"));
  }, []);

  const current = INTENTS.find((i) => i.key === intent) ?? INTENTS[0];

  function pickIntent(next: IntentDef) {
    setIntent(next.key);
    setQuestion(next.defaultQuestion);
    setResponse(null);
    setError(null);
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!question.trim()) return;
    setBusy(true);
    setError(null);
    setResponse(null);
    try {
      const cleanProfile: AdvisorProfile | null = current.needsProfile
        ? {
            age: profile.age ?? null,
            investment_horizon_years: profile.investment_horizon_years ?? null,
            risk_tolerance: profile.risk_tolerance ?? null,
            monthly_sip_capacity_inr: profile.monthly_sip_capacity_inr ?? null,
          }
        : null;
      const res = await api.advisorAsk({
        intent: current.key,
        question: question.trim(),
        profile: cleanProfile,
      });
      setResponse(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Advisor call failed");
    } finally {
      setBusy(false);
    }
  }

  const llmDisabled = config && !config.llm_configured;
  const marketDisabledForIntent = current.requiresNews && config && !config.news_configured;

  return (
    <div className="space-y-5">
      <Card>
        <CardHeader>
          <div className="flex items-start justify-between gap-4">
            <div>
              <CardTitle className="flex items-center gap-2">
                <Bot className="h-5 w-5 text-[hsl(var(--brand-from))]" />
                Portfolio advisor
              </CardTitle>
              <CardDescription className="mt-1">
                Grounded LLM analysis of your own portfolio data. Educational only —
                never treated as investment advice.
              </CardDescription>
            </div>
            {config && (
              <div className="text-right text-xs text-slate-400">
                <div>Model: <span className="text-slate-200">{config.llm_model}</span></div>
                <div>Daily limit: <span className="text-slate-200">{config.daily_call_limit}</span></div>
                <div>
                  News:{" "}
                  <span className={config.news_configured ? "text-emerald-300" : "text-amber-300"}>
                    {config.news_configured ? "enabled" : "disabled"}
                  </span>
                </div>
              </div>
            )}
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          {configError && (
            <p className="rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-sm text-red-300">
              {configError}
            </p>
          )}
          {llmDisabled && (
            <p className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-sm text-amber-200">
              <AlertTriangle className="mr-2 inline h-4 w-4" />
              Advisor is not configured on this server. Set{" "}
              <code className="text-amber-100">ADVISOR_LLM_API_KEY</code> to enable it.
            </p>
          )}
          {marketDisabledForIntent && (
            <p className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-sm text-amber-200">
              <AlertTriangle className="mr-2 inline h-4 w-4" />
              This question needs a market-news provider. Set{" "}
              <code className="text-amber-100">ADVISOR_NEWS_API_KEY</code> to unlock it.
            </p>
          )}

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {INTENTS.map((it) => {
              const active = it.key === intent;
              return (
                <button
                  key={it.key}
                  type="button"
                  onClick={() => pickIntent(it)}
                  className={
                    "rounded-xl border p-4 text-left transition " +
                    (active
                      ? "border-[hsl(var(--brand-from))] bg-slate-800/70 shadow-[0_0_18px_-6px_hsl(var(--brand-from)/0.6)]"
                      : "border-slate-800/70 bg-slate-900/40 hover:border-slate-700 hover:bg-slate-800/50")
                  }
                >
                  <div className="text-sm font-semibold text-slate-100">{it.title}</div>
                  <div className="mt-1 text-xs text-slate-400">{it.description}</div>
                  {it.requiresNews && (
                    <div className="mt-2 text-[10px] uppercase tracking-wider text-amber-300/80">
                      Needs live news
                    </div>
                  )}
                </button>
              );
            })}
          </div>

          <form onSubmit={onSubmit} className="space-y-3">
            {current.needsProfile && (
              <div className="grid gap-3 rounded-xl border border-slate-800/70 bg-slate-900/40 p-4 sm:grid-cols-2 lg:grid-cols-4">
                <label className="text-xs text-slate-400">
                  Age
                  <Input
                    type="number"
                    min={18}
                    max={100}
                    value={profile.age ?? ""}
                    onChange={(e) =>
                      setProfile((p) => ({
                        ...p,
                        age: e.target.value ? Number(e.target.value) : null,
                      }))
                    }
                    className="mt-1"
                  />
                </label>
                <label className="text-xs text-slate-400">
                  Horizon (years)
                  <Input
                    type="number"
                    min={1}
                    max={50}
                    value={profile.investment_horizon_years ?? ""}
                    onChange={(e) =>
                      setProfile((p) => ({
                        ...p,
                        investment_horizon_years: e.target.value ? Number(e.target.value) : null,
                      }))
                    }
                    className="mt-1"
                  />
                </label>
                <label className="text-xs text-slate-400">
                  Risk tolerance
                  <select
                    value={profile.risk_tolerance ?? ""}
                    onChange={(e) =>
                      setProfile((p) => ({
                        ...p,
                        risk_tolerance:
                          (e.target.value as AdvisorProfile["risk_tolerance"]) || null,
                      }))
                    }
                    className="mt-1 h-10 w-full rounded-lg border border-slate-700/70 bg-slate-900/60 px-3 text-sm text-slate-100"
                  >
                    <option value="">—</option>
                    <option value="low">Low</option>
                    <option value="moderate">Moderate</option>
                    <option value="high">High</option>
                  </select>
                </label>
                <label className="text-xs text-slate-400">
                  Monthly SIP capacity (₹)
                  <Input
                    type="number"
                    min={0}
                    value={profile.monthly_sip_capacity_inr ?? ""}
                    onChange={(e) =>
                      setProfile((p) => ({
                        ...p,
                        monthly_sip_capacity_inr: e.target.value ? Number(e.target.value) : null,
                      }))
                    }
                    className="mt-1"
                  />
                </label>
              </div>
            )}

            <label className="block text-xs text-slate-400">
              Your question
              <textarea
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                rows={3}
                className="mt-1 w-full rounded-lg border border-slate-700/70 bg-slate-900/60 px-3 py-2 text-sm text-slate-100"
                maxLength={2000}
              />
            </label>

            <div className="flex items-center justify-between">
              <p className="text-xs text-slate-500">
                {question.length}/2000 chars
              </p>
              <Button type="submit" disabled={busy || llmDisabled === true}>
                {busy ? (
                  <>
                    <Loader2 className="mr-2 h-4 w-4 animate-spin" /> Thinking…
                  </>
                ) : (
                  <>
                    <Sparkles className="mr-2 h-4 w-4" /> Ask advisor
                  </>
                )}
              </Button>
            </div>
          </form>

          {error && (
            <p className="rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-sm text-red-300">
              {error}
            </p>
          )}
        </CardContent>
      </Card>

      {response && <AdvisorResult response={response} />}
    </div>
  );
}

function AdvisorResult({ response }: { response: AdvisorResponse }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Advisor response</CardTitle>
        <CardDescription>
          Intent: <span className="text-slate-200">{response.intent}</span>
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <p className="text-sm text-slate-200">{response.summary}</p>

        {response.findings.length > 0 && (
          <ul className="space-y-3">
            {response.findings.map((f, i) => (
              <FindingCard key={i} finding={f} />
            ))}
          </ul>
        )}

        {response.questions_for_user.length > 0 && (
          <div className="rounded-xl border border-slate-800/70 bg-slate-900/40 p-4">
            <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Questions for you
            </div>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-200">
              {response.questions_for_user.map((q, i) => (
                <li key={i}>{q}</li>
              ))}
            </ul>
          </div>
        )}

        <p className="border-t border-slate-800/70 pt-3 text-xs italic text-slate-500">
          {response.disclaimer}
        </p>
      </CardContent>
    </Card>
  );
}

function FindingCard({ finding }: { finding: AdvisorFinding }) {
  return (
    <li className="rounded-xl border border-slate-800/70 bg-slate-900/40 p-4">
      <div className="flex items-start justify-between gap-3">
        <h4 className="text-sm font-semibold text-slate-100">{finding.title}</h4>
        <span
          className={
            "shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider " +
            VERDICT_STYLES[finding.verdict]
          }
        >
          {finding.verdict.replace("_", " ")}
        </span>
      </div>
      <p className="mt-2 text-sm text-slate-300">{finding.why}</p>
      {finding.evidence.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1">
          {finding.evidence.map((e, i) => (
            <span
              key={i}
              className="rounded-md border border-slate-700/70 bg-slate-800/60 px-2 py-0.5 text-[11px] text-slate-300"
            >
              {e}
            </span>
          ))}
        </div>
      )}
      {finding.next_step && (
        <p className="mt-2 text-xs text-slate-400">
          <span className="font-semibold text-slate-300">Next step:</span>{" "}
          {finding.next_step}
        </p>
      )}
    </li>
  );
}
