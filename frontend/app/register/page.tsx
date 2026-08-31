"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Mail } from "lucide-react";

import { AuthCard } from "@/components/marketing/auth-card";
import { AuthShell } from "@/components/marketing/auth-shell";
import { GoogleSignInButton } from "@/components/marketing/google-signin-button";
import { PasswordInput } from "@/components/marketing/password-input";
import { SocialButton } from "@/components/marketing/social-button";
import { ApiError, api, setToken } from "@/lib/api";

export default function RegisterPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await api.register(email, password);
      // auto-login after registration
      const tok = await api.login(email, password);
      setToken(tok.access_token);
      router.replace("/dashboard");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Registration failed");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthShell>
      <AuthCard
        title="Create your account"
        subtitle="Sign up with email or continue with Google"
        socialRow={
          <>
            <GoogleSignInButton onError={setError} />
            <SocialButton provider="apple" label="Continue with Apple" />
          </>
        }
        footer={
          <>
            Already have an account?{" "}
            <Link
              href="/login"
              className="font-semibold text-[hsl(var(--brand-from))] hover:underline"
            >
              Sign in
            </Link>
          </>
        }
      >
        <form onSubmit={onSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <label htmlFor="email" className="sr-only">
              Email
            </label>
            <div className="relative">
              <Mail
                aria-hidden
                className="pointer-events-none absolute inset-y-0 left-3 my-auto h-4 w-4 text-slate-500"
              />
              <input
                id="email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                autoComplete="email"
                placeholder="Email"
                className="flex h-11 w-full rounded-xl border border-slate-700/70 bg-slate-900/50 py-2 pl-10 pr-3 text-sm text-slate-100 placeholder:text-slate-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[hsl(var(--brand-from))] disabled:cursor-not-allowed disabled:opacity-50"
              />
            </div>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="password" className="sr-only">
              Password
            </label>
            <PasswordInput
              id="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={8}
              autoComplete="new-password"
              placeholder="Password (min 8 chars)"
            />
          </div>

          {error && (
            <p className="rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-sm text-red-300">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="auth-glow inline-flex h-11 w-full items-center justify-center rounded-xl text-sm font-semibold text-white transition-transform hover:scale-[1.01] disabled:cursor-not-allowed disabled:opacity-70"
            style={{
              background:
                "linear-gradient(90deg, hsl(var(--brand-from)), hsl(var(--brand-mid)) 50%, hsl(var(--brand-to)))",
            }}
          >
            {submitting ? "Creating…" : "Create account"}
          </button>
        </form>
      </AuthCard>
    </AuthShell>
  );
}
