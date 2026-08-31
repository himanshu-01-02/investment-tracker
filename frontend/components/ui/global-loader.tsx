"use client";

import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";

import { useGlobalLoading } from "@/lib/loading";

const SHOW_DELAY_MS = 150;

/**
 * Full-screen loading overlay. Renders whenever any API request is in flight.
 * Uses a small show-delay so very fast (<150 ms) calls don't flash.
 */
export function GlobalLoader() {
  const loading = useGlobalLoading();
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    if (!loading) {
      setVisible(false);
      return;
    }
    const t = setTimeout(() => setVisible(true), SHOW_DELAY_MS);
    return () => clearTimeout(t);
  }, [loading]);

  if (!visible) return null;

  return (
    <div
      role="status"
      aria-live="polite"
      aria-label="Loading"
      className="fixed inset-0 z-[100] flex items-center justify-center bg-background/70 backdrop-blur-sm"
    >
      <div className="flex flex-col items-center gap-3 rounded-lg border border-border bg-card px-6 py-4 shadow-lg">
        <Loader2 className="h-8 w-8 animate-spin text-primary" />
        <span className="text-sm text-muted-foreground">Loading…</span>
      </div>
    </div>
  );
}
