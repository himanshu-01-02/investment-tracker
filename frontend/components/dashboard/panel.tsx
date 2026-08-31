import * as React from "react";
import { cn } from "@/lib/utils";

/**
 * Glass panel — the standard container for dashboard cards. Dark base,
 * subtle border, rounded-2xl, soft inner highlight. Use this everywhere a
 * Card was used before for visual consistency with the new layout.
 */
export function Panel({
  className,
  interactive = false,
  ...props
}: React.HTMLAttributes<HTMLDivElement> & { interactive?: boolean }) {
  return (
    <div
      className={cn(
        "rounded-2xl backdrop-blur-md",
        interactive ? "glass-panel" : "border border-slate-800/70 bg-slate-900/40",
        className,
      )}
      style={
        interactive
          ? undefined
          : {
              boxShadow:
                "inset 0 1px 0 hsl(255 100% 100% / 0.04), 0 1px 0 hsl(0 0% 0% / 0.4)",
            }
      }
      {...props}
    />
  );
}

export function PanelHeader({
  className,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        "flex flex-col gap-1 px-5 pt-5 sm:flex-row sm:items-center sm:justify-between",
        className,
      )}
      {...props}
    />
  );
}

export function PanelTitle({
  className,
  ...props
}: React.HTMLAttributes<HTMLHeadingElement>) {
  return (
    <h3
      className={cn(
        "font-display text-lg font-semibold tracking-tight text-slate-100",
        className,
      )}
      {...props}
    />
  );
}

export function PanelDescription({
  className,
  ...props
}: React.HTMLAttributes<HTMLParagraphElement>) {
  return (
    <p className={cn("text-xs text-slate-400", className)} {...props} />
  );
}

export function PanelContent({
  className,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("p-5", className)} {...props} />;
}

export function PanelFooter({
  className,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        "flex items-center justify-between gap-2 border-t border-slate-800/70 px-5 py-3",
        className,
      )}
      {...props}
    />
  );
}
