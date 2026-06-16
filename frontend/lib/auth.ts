"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { ApiError, api, getToken, setToken, type UserPublic } from "@/lib/api";

/** Redirects to /login when no/invalid token; returns the current user once loaded. */
export function useAuthGuard() {
  const router = useRouter();
  const [user, setUser] = useState<UserPublic | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!getToken()) {
      router.replace("/login");
      return;
    }
    api
      .me()
      .then(setUser)
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) {
          setToken(null);
          router.replace("/login");
        } else {
          setError(err instanceof Error ? err.message : "Failed to load user");
        }
      });
  }, [router]);

  return { user, error };
}

export function logout(router: ReturnType<typeof useRouter>) {
  setToken(null);
  router.replace("/login");
}
