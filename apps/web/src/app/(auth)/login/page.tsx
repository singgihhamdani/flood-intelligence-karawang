"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AlertTriangle, ArrowLeft, Droplets, Loader2, Lock } from "lucide-react";

import { Button } from "@/components/ui/button";
import { ApiProblemError } from "@/lib/api/client";
import { useLoginMutation } from "@/lib/api/queries";
import { publicEnv } from "@/lib/config/env";

export default function LoginPage() {
  const router = useRouter();
  const loginMutation = useLoginMutation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    try {
      await loginMutation.mutateAsync({ email: email.trim(), password });
      router.push("/map");
    } catch {
      // Handled via loginMutation.error
    }
  };

  const errorMessage =
    loginMutation.error instanceof ApiProblemError
      ? loginMutation.error.problem.detail
      : loginMutation.error instanceof Error
        ? loginMutation.error.message
        : null;

  return (
    <main className="flex min-h-screen flex-col items-center justify-center bg-surface px-4 py-10">
      <div className="w-full max-w-md rounded-xl border border-border bg-background p-6 shadow-sm">
        {publicEnv.NEXT_PUBLIC_PROTOTYPE_MODE && (
          <div
            role="status"
            className="mb-4 flex items-center justify-center gap-1.5 rounded-md border border-warning/35 bg-warning/10 px-2.5 py-1.5 text-[11px] font-medium text-foreground"
          >
            <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-warning" aria-hidden="true" />
            <span>Prototype — data non-resmi</span>
          </div>
        )}
        <div className="mb-5 flex items-center gap-3">
          <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary text-primary-foreground">
            <Droplets className="h-5 w-5" aria-hidden="true" />
          </span>
          <div>
            <h1 className="text-base font-semibold text-foreground">Flood Intelligence Platform</h1>
            <p className="text-xs text-muted-foreground">
              Pilot Kabupaten Karawang · Autentikasi Sesi Lokal
            </p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <label htmlFor="email" className="block text-xs font-medium text-foreground">
              Email
            </label>
            <input
              id="email"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="analyst@karawang.local"
              className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm text-foreground outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="password" className="block text-xs font-medium text-foreground">
              Kata Sandi
            </label>
            <input
              id="password"
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••••••"
              className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm text-foreground outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
            />
          </div>

          {errorMessage && (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-md border border-danger/35 bg-danger/10 px-3 py-2 text-xs text-danger"
            >
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>{errorMessage}</span>
            </div>
          )}

          <Button type="submit" className="w-full" disabled={loginMutation.isPending}>
            {loginMutation.isPending ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                Memeriksa kredensial...
              </>
            ) : (
              <>
                <Lock className="h-3.5 w-3.5" aria-hidden="true" />
                Masuk
              </>
            )}
          </Button>
        </form>

        <div className="mt-5 space-y-2 border-t border-border pt-4 text-[11px] text-muted-foreground">
          <p className="leading-relaxed">
            Akun prototype dibuat melalui CLI (
            <code className="rounded bg-surface px-1 py-0.5 font-mono text-[10px]">
              python -m app.cli bootstrap-admin / create-user
            </code>
            ) dengan hash Argon2id dan sesi cookie HttpOnly + CSRF.
          </p>
          <Link
            href="/map"
            className="inline-flex items-center gap-1 font-medium text-primary hover:underline"
          >
            <ArrowLeft className="h-3 w-3" aria-hidden="true" />
            Kembali ke Map Explorer
          </Link>
        </div>
      </div>
    </main>
  );
}
