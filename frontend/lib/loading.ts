/**
 * Global loading counter for in-flight API requests.
 *
 * This is a plain module-level store (not React context) so that the API
 * client in `lib/api.ts` can update it from non-component code via simple
 * `incLoading()` / `decLoading()` calls. React components subscribe via
 * the `useGlobalLoading()` hook below.
 */

import { useSyncExternalStore } from "react";

type Listener = () => void;

let count = 0;
const listeners = new Set<Listener>();

function emit(): void {
  for (const l of listeners) l();
}

export function incLoading(): void {
  count += 1;
  emit();
}

export function decLoading(): void {
  count = Math.max(0, count - 1);
  emit();
}

export function getLoadingCount(): number {
  return count;
}

function subscribe(cb: Listener): () => void {
  listeners.add(cb);
  return () => {
    listeners.delete(cb);
  };
}

function getSnapshot(): number {
  return count;
}

function getServerSnapshot(): number {
  return 0;
}

export function useGlobalLoading(): boolean {
  const c = useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);
  return c > 0;
}
