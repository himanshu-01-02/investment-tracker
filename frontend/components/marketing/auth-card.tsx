"use client";

import * as React from "react";
import { LineChart } from "lucide-react";

import { cn } from "@/lib/utils";

export interface AuthCardProps {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
  socialRow?: React.ReactNode;
  footer?: React.ReactNode;
  className?: string;
}

export function AuthCard({
  title,
  subtitle,
  children,
  socialRow,
  footer,
  className,
}: AuthCardProps) {
  return (
    <div
      className={cn(
        "gradient-border auth-glow relative w-full max-w-[420px] rounded-[28px] border border-white/5 bg-slate-950/55 p-8 backdrop-blur-2xl",
        "transition-transform duration-500 ease-out will-change-transform",
        "lg:[transform:rotateY(8deg)_rotateX(2deg)] lg:hover:[transform:rotateY(0deg)_rotateX(0deg)]",
        "sm:p-10",
        "before:!p-[1.5px]",
        className,
      )}
      style={{
        transformStyle: "preserve-3d",
        transformOrigin: "center",
        boxShadow:
          "0 0 0 1px hsl(var(--brand-from) / 0.25), 0 30px 80px -20px hsl(var(--brand-mid) / 0.55), 0 50px 120px -40px hsl(var(--brand-to) / 0.55), inset 0 1px 0 hsl(255 100% 100% / 0.06)",
      }}
    >
      <div className="relative z-10">
        <div className="flex flex-col items-center text-center">
          <div className="relative">
            <span
              aria-hidden
              className="absolute inset-0 -z-10 rounded-2xl blur-xl"
              style={{
                background:
                  "linear-gradient(135deg, hsl(var(--brand-from) / 0.55), hsl(var(--brand-to) / 0.55))",
              }}
            />
            <span
              className="inline-flex h-14 w-14 items-center justify-center rounded-2xl text-white shadow-glow"
              style={{
                background:
                  "linear-gradient(135deg, hsl(var(--brand-from)), hsl(var(--brand-mid)) 55%, hsl(var(--brand-to)))",
              }}
            >
              <LineChart className="h-7 w-7" strokeWidth={2.5} />
            </span>
          </div>
          <p className="mt-4 font-display text-2xl font-bold tracking-wide text-slate-100">
            INVESTMENT <span className="gradient-text">TRACKER</span>
          </p>
          <p className="mt-1 text-[10px] font-semibold uppercase tracking-[0.35em] text-slate-400">
            Track. Analyze. Grow.
          </p>

          <h2 className="mt-6 font-display text-2xl font-semibold text-slate-100">
            <span className="gradient-text">{title}</span>
          </h2>
          {subtitle && (
            <p className="mt-1 text-sm text-slate-400">{subtitle}</p>
          )}
        </div>

        <div className="mt-8">{children}</div>

        {socialRow && (
          <>
            <div className="my-6 flex items-center gap-3">
              <span className="h-px flex-1 bg-slate-700/60" />
              <span className="text-[11px] uppercase tracking-widest text-slate-500">
                or
              </span>
              <span className="h-px flex-1 bg-slate-700/60" />
            </div>
            <div className="space-y-3">{socialRow}</div>
          </>
        )}

        {footer && (
          <div className="mt-6 text-center text-sm text-slate-400">
            {footer}
          </div>
        )}
      </div>
    </div>
  );
}
