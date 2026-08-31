import * as React from "react";
import { Bell, Globe, PieChart, TrendingUp } from "lucide-react";

import { BotIllustration } from "./bot-illustration";
import { FeatureTile } from "./feature-tile";

export function MarketingHero() {
  return (
    <section className="relative hidden h-full w-full max-w-[640px] flex-col justify-between gap-10 py-12 lg:flex">
      <header className="max-w-xl">
        <h1 className="font-display text-5xl font-bold leading-[1.05] tracking-tight text-slate-100 xl:text-6xl">
          Smarter <span className="gradient-text">investing.</span>
          <br />
          Better <span className="gradient-text">future.</span>
        </h1>
        <p className="mt-5 max-w-md text-base leading-relaxed text-slate-400">
          Track your Indian and US portfolios in one place — holdings, gold,
          PPF, goals and tax — with insights that help you grow wealth.
        </p>
      </header>

      <div className="relative flex flex-1 items-center justify-center">
        <div
          aria-hidden
          className="absolute inset-0 -z-10 mx-auto h-[460px] max-w-[460px] rounded-full opacity-70 blur-3xl"
          style={{
            background:
              "radial-gradient(circle, hsl(var(--brand-mid) / 0.45), transparent 60%)",
          }}
        />
        <BotIllustration className="w-[400px]" />
      </div>

      <div className="grid w-full max-w-[600px] grid-cols-2 gap-3">
        <FeatureTile
          icon={PieChart}
          title="Portfolio Tracking"
          description="Track your investments in real-time with advanced analytics."
        />
        <FeatureTile
          icon={TrendingUp}
          title="AI Insights"
          description="Smarter recommendations to guide your portfolio decisions."
        />
        <FeatureTile
          icon={Globe}
          title="Industry Analysis"
          description="Discover trending industries and future growth opportunities."
        />
        <FeatureTile
          icon={Bell}
          title="Smart Alerts"
          description="Personalised alerts for market moves that matter to you."
        />
      </div>
    </section>
  );
}
