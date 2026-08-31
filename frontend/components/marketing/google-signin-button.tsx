"use client";

import { useEffect, useRef } from "react";
import { useRouter } from "next/navigation";

import { ApiError, api, setToken } from "@/lib/api";
import { SocialButton } from "./social-button";

type CredentialResponse = { credential?: string };

type GoogleIdApi = {
  accounts: {
    id: {
      initialize: (config: {
        client_id: string;
        callback: (response: CredentialResponse) => void;
      }) => void;
      renderButton: (parent: HTMLElement, options: Record<string, unknown>) => void;
    };
  };
};

declare global {
  interface Window {
    google?: GoogleIdApi;
  }
}

const CLIENT_ID = process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID;
const SCRIPT_SRC = "https://accounts.google.com/gsi/client";

/** Renders Google's official sign-in button; falls back to a disabled button
 * when NEXT_PUBLIC_GOOGLE_CLIENT_ID is not configured. */
export function GoogleSignInButton({ onError }: { onError?: (message: string) => void }) {
  const router = useRouter();
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!CLIENT_ID) return;
    let cancelled = false;

    async function handleCredential(response: CredentialResponse) {
      if (!response.credential) return;
      try {
        const tok = await api.googleLogin(response.credential);
        setToken(tok.access_token);
        router.replace("/dashboard");
      } catch (err) {
        onError?.(err instanceof ApiError ? err.message : "Google sign-in failed");
      }
    }

    function init() {
      if (cancelled || !window.google || !containerRef.current) return;
      window.google.accounts.id.initialize({
        client_id: CLIENT_ID as string,
        callback: handleCredential,
      });
      window.google.accounts.id.renderButton(containerRef.current, {
        theme: "outline",
        size: "large",
        width: 320,
        text: "continue_with",
        shape: "pill",
      });
    }

    const existing = document.querySelector<HTMLScriptElement>(`script[src="${SCRIPT_SRC}"]`);
    if (window.google) {
      init();
    } else if (existing) {
      existing.addEventListener("load", init, { once: true });
    } else {
      const script = document.createElement("script");
      script.src = SCRIPT_SRC;
      script.async = true;
      script.defer = true;
      script.addEventListener("load", init, { once: true });
      document.head.appendChild(script);
    }

    return () => {
      cancelled = true;
    };
  }, [router, onError]);

  if (!CLIENT_ID) {
    return <SocialButton provider="google" label="Continue with Google" />;
  }
  return <div ref={containerRef} className="flex justify-center" />;
}
