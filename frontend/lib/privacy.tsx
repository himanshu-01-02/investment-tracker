"use client";

/**
 * Privacy / "hide money" toggle context.
 *
 * Single in-memory boolean — when `hidden` is true, every `<Money>` rendered
 * within the provider shows a fixed asterisk placeholder instead of the
 * underlying currency value. Default is hidden so amounts stay private until
 * the user explicitly reveals them.
 */

import * as React from "react";

const MASK = "******";

type PrivacyContextValue = {
  hidden: boolean;
  toggle: () => void;
  setHidden: (v: boolean) => void;
};

const PrivacyContext = React.createContext<PrivacyContextValue | null>(null);

export function PrivacyProvider({ children }: { children: React.ReactNode }) {
  const [hidden, setHidden] = React.useState(true);
  const toggle = React.useCallback(() => setHidden((v) => !v), []);
  const value = React.useMemo<PrivacyContextValue>(
    () => ({ hidden, toggle, setHidden }),
    [hidden, toggle],
  );
  return <PrivacyContext.Provider value={value}>{children}</PrivacyContext.Provider>;
}

export function usePrivacy(): PrivacyContextValue {
  const ctx = React.useContext(PrivacyContext);
  if (!ctx) {
    // Allow components to be rendered outside the provider (e.g. login page);
    // they simply behave as if values are visible.
    return { hidden: false, toggle: () => {}, setHidden: () => {} };
  }
  return ctx;
}

/**
 * Render a currency / money value that is automatically masked when the
 * privacy toggle is active. Use for inline strings:
 *   <Money>{inr(summary.total_value_inr)}</Money>
 */
export function Money({ children }: { children: React.ReactNode }) {
  const { hidden } = usePrivacy();
  if (hidden) return <span aria-label="hidden">{MASK}</span>;
  return <>{children}</>;
}

/** Imperative helper for places that build composite strings (e.g. card subtitles). */
export function maskValue(value: string, hidden: boolean): string {
  return hidden ? MASK : value;
}
