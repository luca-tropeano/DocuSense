"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Activity,
  ArrowRight,
  FileClock,
  Gauge,
  Network,
  ShieldCheck,
  Target,
  Users,
} from "lucide-react";
import Alert from "@/components/Alert";
import Spinner from "@/components/Spinner";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";

type Health = { status: string; ollama: boolean };

const sections = [
  {
    href: "/dashboard/engineering",
    label: "Diagnostica e metriche",
    description: "Stato del backend, contatori, errori 5xx e benchmark.",
    icon: Network,
  },
  {
    href: "/dashboard/audit",
    label: "Audit log",
    description: "Accessi, upload, letture e modifiche registrate nel sistema.",
    icon: FileClock,
  },
  {
    href: "/dashboard/eval",
    label: "Qualità RAG",
    description: "Case di valutazione e conformità delle risposte.",
    icon: Target,
  },
  {
    href: "/dashboard/security",
    label: "Sicurezza documenti",
    description: "Cifratura, originali e policy di conservazione.",
    icon: ShieldCheck,
  },
  {
    href: "/dashboard/admin",
    label: "Utenti",
    description: "Account, ruoli e stato attivo. Utile solo con più utenti.",
    icon: Users,
  },
];

export default function AdvancedSettingsPage() {
  const router = useRouter();
  const { user, loading } = useAuth();
  const [health, setHealth] = useState<Health | null>(null);
  const [appMode, setAppMode] = useState<string>("web");
  const [privacyMode, setPrivacyMode] = useState<string>("off");

  useEffect(() => {
    if (!loading && user?.role !== "admin") router.replace("/dashboard");
  }, [loading, user, router]);

  useEffect(() => {
    api.config
      .get()
      .then((config) => {
        setAppMode(config.app_mode);
        setPrivacyMode(config.privacy_mode);
      })
      .catch(() => undefined);
    fetch("/api/health")
      .then((response) => (response.ok ? response.json() : null))
      .then((data: Health | null) => setHealth(data))
      .catch(() => undefined);
  }, []);

  if (loading || user?.role !== "admin") {
    return (
      <main className="flex min-h-screen items-center justify-center bg-slate-50">
        <div className="flex flex-col items-center gap-3 text-slate-500">
          <Spinner size={28} />
          <p className="text-sm">Verifica degli permessi…</p>
        </div>
      </main>
    );
  }

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center gap-3">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-50 text-brand-700">
            <Gauge size={20} />
          </span>
          <div>
            <h2 className="text-lg font-semibold text-slate-900">Stato del sistema</h2>
            <p className="text-sm text-slate-500">
              Informazioni riservate al proprietario dell&apos;installazione.
            </p>
          </div>
        </div>
        <dl className="mt-6 grid gap-4 sm:grid-cols-3">
          <div className="rounded-xl bg-slate-50 p-4">
            <dt className="text-xs uppercase tracking-wide text-slate-500">Backend</dt>
            <dd className="mt-1 text-sm font-semibold text-slate-900">
              {health?.status === "ok" ? "Pronto" : "Non raggiungibile"}
            </dd>
          </div>
          <div className="rounded-xl bg-slate-50 p-4">
            <dt className="text-xs uppercase tracking-wide text-slate-500">Ollama</dt>
            <dd className="mt-1 text-sm font-semibold text-slate-900">
              {health?.ollama ? "Pronto" : "Non pronto"}
            </dd>
          </div>
          <div className="rounded-xl bg-slate-50 p-4">
            <dt className="text-xs uppercase tracking-wide text-slate-500">Modalità</dt>
            <dd className="mt-1 text-sm font-semibold text-slate-900">
              {appMode === "single_user" ? "Personale" : "Web"} ·{" "}
              {privacyMode === "anon" ? "Anonima" : "Standard"}
            </dd>
          </div>
        </dl>
        {health?.status !== "ok" && (
          <div className="mt-4">
            <Alert
              variant="error"
              message="Il backend non risponde: controlla che i servizi locali siano avviati."
            />
          </div>
        )}
      </section>

      <section className="grid gap-4 md:grid-cols-2">
        {sections.map(({ href, label, description, icon: Icon }) => (
          <Link
            key={href}
            href={href}
            className="group flex items-start gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-brand-300 hover:shadow-md"
          >
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-slate-100 text-slate-600 group-hover:bg-brand-50 group-hover:text-brand-700">
              <Icon size={20} />
            </span>
            <span className="min-w-0 flex-1">
              <span className="block font-semibold text-slate-900">{label}</span>
              <span className="mt-1 block text-sm text-slate-500">{description}</span>
            </span>
            <ArrowRight size={18} className="mt-1 shrink-0 text-slate-400" />
          </Link>
        ))}
      </section>

      <p className="flex items-center gap-2 text-xs text-slate-500">
        <Activity size={15} />
        Queste funzioni non sono necessarie per studiare: sono a disposizione per
        manutenzione e verifica del sistema.
      </p>
    </div>
  );
}
