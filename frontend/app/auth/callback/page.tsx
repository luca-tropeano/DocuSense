"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { CheckCircle2, Network } from "lucide-react";
import Alert from "@/components/Alert";
import Spinner from "@/components/Spinner";
import { useAuth } from "@/lib/auth";

export default function AuthCallbackPage() {
  const router = useRouter();
  const { finishWithToken } = useAuth();
  const started = useRef(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);

  useEffect(() => {
    if (started.current) return;
    started.current = true;

    const params = new URLSearchParams(window.location.hash.replace(/^#/, ""));
    const token = params.get("token");
    if (!token) {
      setError(params.get("error") || "Accesso SSO non completato.");
      return;
    }
    finishWithToken(token)
      .then(() => {
        setDone(true);
        router.replace("/dashboard");
      })
      .catch((err: unknown) => {
        setError(
          err instanceof Error ? err.message : "Impossibile completare l'accesso SSO.",
        );
      });
  }, [finishWithToken, router]);

  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-50 px-6">
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-card">
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-brand-600 text-white">
          <Network size={24} />
        </div>
        <h1 className="mt-5 text-xl font-semibold text-slate-900">Accesso SSO</h1>

        {error ? (
          <>
            <div className="mt-5">
              <Alert variant="error" message={error} />
            </div>
            <Link
              href="/login"
              className="btn-primary mt-6 inline-flex w-full items-center justify-center"
            >
              Torna al login
            </Link>
          </>
        ) : done ? (
          <p className="mt-5 flex items-center justify-center gap-2 text-sm text-emerald-700">
            <CheckCircle2 size={18} /> Accesso effettuato, reindirizzamento…
          </p>
        ) : (
          <div className="mt-5 flex flex-col items-center gap-3 text-slate-500">
            <Spinner size={28} />
            <p className="text-sm">Verifica dell&apos;identità in corso…</p>
          </div>
        )}
      </div>
    </main>
  );
}
