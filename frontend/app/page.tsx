"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { bootstrapSession } from "@/lib/api";

export default function HomePage() {
  const router = useRouter();
  useEffect(() => {
    bootstrapSession().then((ok) => router.replace(ok ? "/dashboard" : "/login"));
  }, [router]);
  return (
    <main className="flex min-h-screen items-center justify-center text-muted-foreground">
      Loading…
    </main>
  );
}
