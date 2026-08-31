"use client";

import * as React from "react";
import { Apple } from "lucide-react";

import { cn } from "@/lib/utils";

type Provider = "google" | "apple";

export interface SocialButtonProps {
  provider: Provider;
  label: string;
  className?: string;
}

function GoogleIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      className="h-4 w-4"
      aria-hidden="true"
      xmlns="http://www.w3.org/2000/svg"
    >
      <path
        fill="#EA4335"
        d="M12 10.2v3.93h5.5c-.24 1.4-1.65 4.1-5.5 4.1-3.31 0-6.01-2.74-6.01-6.13S8.69 5.97 12 5.97c1.88 0 3.14.8 3.86 1.49l2.63-2.54C16.86 3.42 14.65 2.5 12 2.5 6.86 2.5 2.7 6.66 2.7 11.8s4.16 9.3 9.3 9.3c5.37 0 8.93-3.77 8.93-9.07 0-.61-.07-1.07-.16-1.53H12z"
      />
      <path
        fill="#34A853"
        d="M3.94 7.32 6.96 9.5c.82-1.6 2.4-2.7 4.04-2.7 1.88 0 3.14.8 3.86 1.49l2.63-2.54C16.86 3.42 14.65 2.5 12 2.5 8.34 2.5 5.18 4.6 3.94 7.32z"
        opacity="0"
      />
    </svg>
  );
}

export function SocialButton({ provider, label, className }: SocialButtonProps) {
  const Icon = provider === "google" ? GoogleIcon : () => <Apple className="h-4 w-4" />;
  return (
    <button
      type="button"
      aria-disabled="true"
      disabled
      title="Coming soon"
      className={cn(
        "flex w-full items-center justify-center gap-3 rounded-xl border border-slate-700/70 bg-slate-900/40 px-4 py-2.5 text-sm font-medium text-slate-200",
        "transition-colors hover:bg-slate-900/60",
        "disabled:cursor-not-allowed disabled:opacity-60",
        className,
      )}
    >
      <Icon />
      <span>{label}</span>
    </button>
  );
}
