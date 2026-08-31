import * as React from "react";
import type { LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";

export interface FeatureTileProps {
  icon: LucideIcon;
  title: string;
  description: string;
  className?: string;
}

export function FeatureTile({ icon: Icon, title, description, className }: FeatureTileProps) {
  return (
    <div
      className={cn(
        "gradient-border group relative overflow-hidden rounded-xl bg-marketing-bg2/60 p-4 backdrop-blur-sm",
        "transition-colors hover:bg-marketing-bg2/80",
        className,
      )}
    >
      <div className="relative z-10 flex items-start gap-3">
        <span
          aria-hidden
          className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg"
          style={{
            background:
              "linear-gradient(135deg, hsl(var(--brand-from) / 0.18), hsl(var(--brand-to) / 0.18))",
          }}
        >
          <Icon className="h-4 w-4" style={{ color: "hsl(var(--brand-from))" }} />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-200 [overflow-wrap:normal] [word-break:keep-all]">
            {title}
          </p>
          <p className="mt-1 text-xs leading-relaxed text-slate-400">
            {description}
          </p>
        </div>
      </div>
    </div>
  );
}
