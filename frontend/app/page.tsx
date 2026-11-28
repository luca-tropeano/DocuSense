"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import Spinner from "@/components/Spinner";

export default function HomePage() {
  const router = useRouter();
  const { token, loading } = useAuth();

  useEffect(() => {
    if (loading) return;
    let active = true;
    api.config
      .get()
      .then((config) => {
        if (active) {
          router.replace(
            config.setup_required ? "/setup" : token ? "/dashboard" : "/login",
          );
        }
      })
      .catch(() => {
        if (active) router.replace(token ? "/dashboard" : "/login");
      });
    return () => {
      active = false;
    };
  }, [loading, token, router]);

  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-50">
      <div className="flex flex-col items-center gap-3 text-slate-500">
        <Spinner size={28} />
        <p className="text-sm">Caricamento di DocuSense…</p>
      </div>
    </main>
  );
}
