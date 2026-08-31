"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { ApiError, api, bootstrapSession, getToken, setToken, type UserPublic } from "@/lib/api";

/** Redirects to /login when there's no valid session; returns the current user once loaded. */
export function useAuthGuard() {
  const router = useRouter();
  const [user, setUser] = useState<UserPublic | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    (async () => {
      // Access token lives in memory only; on reload, restore it from the cookie.
      if (!getToken() && !(await bootstrapSession())) {
        router.replace("/login");
        return;
      }
      try {
        const u = await api.me();
        if (active) setUser(u);
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) {
          setToken(null);
          router.replace("/login");
        } else if (active) {
          setError(err instanceof Error ? err.message : "Failed to load user");
        }
      }
    })();
    return () => {
      active = false;
    };
  }, [router]);

  return { user, error };
}

export async function logout(router: ReturnType<typeof useRouter>) {
  try {
    await api.logout();
  } catch {
    // Ignore network errors; we still clear local state below.
  }
  setToken(null);
  router.replace("/login");
}
