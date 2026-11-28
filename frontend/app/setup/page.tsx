"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  CheckCircle2,
  FileSearch,
  LoaderCircle,
  Lock,
  Mail,
  RefreshCw,
  ShieldCheck,
  UserRound,
  XCircle,
} from "lucide-react";
import Alert from "@/components/Alert";
import Spinner from "@/components/Spinner";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";

type SetupStatus = {
  database: boolean;
  ollama: boolean;
  models_ready: boolean;
  missing_models: string[];
  disk_ok: boolean;
  free_gb: number;
  ready: boolean;
};

type Check = { label: string; ok: boolean; detail: string };

function checkList(status: SetupStatus | null): Check[] {
  return [
    {
      label: "Database locale",
      ok: status?.database ?? false,
      detail: "Archivio degli appunti disponibile",
    },
    {
      label: "Motore AI",
      ok: status?.ollama ?? false,
      detail: "Servizio di elaborazione disponibile",
    },
    {
      label: "Modelli di studio",
      ok: status?.models_ready ?? false,
      detail:
        status && status.missing_models.length > 0
          ? `${status.missing_models.length} modello/i ancora in download`
          : "Modelli pronti all'uso",
    },
    {
      label: "Spazio disponibile",
      ok: status?.disk_ok ?? false,
      detail:
        status && status.free_gb > 0
          ? `Circa ${status.free_gb} GB liberi`
          : "Spazio insufficiente",
    },
  ];
}

export default function SetupPage() {
  const router = useRouter();
  const { register, login, loading: authLoading } = useAuth();
  const [checking, setChecking] = useState(true);
  const [status, setStatus] = useState<SetupStatus | null>(null);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const loadStatus = useCallback(async () => {
    const response = await fetch("/api/setup/status");
    if (!response.ok) throw new Error("Backend locale non raggiungibile");
    setStatus((await response.json()) as SetupStatus);
  }, []);

  useEffect(() => {
    let active = true;
    api.config
      .get()
      .then(async (config) => {
        if (!active) return;
        if (!config.setup_required) {
          router.replace("/login");
          return;
        }
        await loadStatus();
      })
      .catch(() => {
        if (active) {
          setError(
            "Impossibile contattare il backend locale. Verifica che i servizi siano avviati.",
          );
        }
      })
      .finally(() => {
        if (active) setChecking(false);
      });
    return () => {
      active = false;
    };
  }, [router, loadStatus]);

  function validate(): string | null {
    if (!email.trim()) return "Inserisci il tuo indirizzo email.";
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim()))
      return "Inserisci un indirizzo email valido.";
    if (password.length < 8)
      return "La password deve contenere almeno 8 caratteri.";
    if (password !== confirmPassword)
      return "Le due password non coincidono.";
    return null;
  }

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    const validationError = validate();
    if (validationError) {
      setError(validationError);
      return;
    }
    setSubmitting(true);
    try {
      await register(email.trim(), password, fullName.trim() || undefined);
      await login(email.trim(), password);
      router.replace("/dashboard");
    } catch (err) {
      const message = err instanceof Error ? err.message : "Configurazione non riuscita.";
      setError(message);
    } finally {
      setSubmitting(false);
    }
  }

  if (checking) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-slate-50">
        <div className="flex flex-col items-center gap-3 text-slate-500">
          <Spinner size={28} />
          <p className="text-sm">Verifica della prima configurazione…</p>
        </div>
      </main>
    );
  }

  const busy = submitting || authLoading;
  const checks = checkList(status);
  const canCreate = Boolean(status?.database && status?.disk_ok);

  return (
    <main className="flex min-h-screen bg-slate-50">
      <section className="relative hidden w-1/2 flex-col justify-between overflow-hidden bg-slate-900 p-12 text-white lg:flex">
        <div className="pointer-events-none absolute -right-24 -top-24 h-96 w-96 rounded-full bg-brand-500/20 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-32 -left-20 h-96 w-96 rounded-full bg-indigo-400/10 blur-3xl" />
        <div className="relative flex items-center gap-3">
          <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-500 shadow-lg shadow-brand-900/40">
            <FileSearch size={22} />
          </span>
          <div>
            <p className="text-lg font-semibold">DocuSense</p>
            <p className="text-sm text-slate-400">Il tuo studio, sul tuo PC</p>
          </div>
        </div>
        <div className="relative space-y-5">
          <h1 className="text-4xl font-semibold leading-tight">
            Un solo passo e sei pronto.
          </h1>
          <p className="max-w-md text-slate-300">
            Crea l&apos;account del proprietario: da ora in poi i tuoi appunti,
            le chat e le impostazioni restano su questa macchina.
          </p>
          <div className="flex flex-wrap gap-2 text-sm text-slate-300">
            <span className="rounded-full bg-white/5 px-3 py-1.5">PDF, DOCX, XLSX</span>
            <span className="rounded-full bg-white/5 px-3 py-1.5">Chat con citazioni</span>
            <span className="rounded-full bg-white/5 px-3 py-1.5">Privacy locale</span>
          </div>
        </div>
        <p className="relative text-xs text-slate-500">
          Nessun servizio online e nessun account condiviso.
        </p>
      </section>

      <section className="flex w-full items-center justify-center px-6 py-12 lg:w-1/2">
        <div className="w-full max-w-md">
          <div className="mb-4 flex items-center justify-between gap-3">
            <span
              className={`flex items-center gap-2 text-sm font-medium ${
                status?.ready ? "text-emerald-700" : "text-amber-700"
              }`}
            >
              {status?.ready ? (
                <CheckCircle2 size={18} />
              ) : (
                <LoaderCircle size={18} className="animate-spin" />
              )}
              {status?.ready ? "Tutto pronto" : "Verifica dei servizi locali"}
            </span>
            <button
              type="button"
              onClick={() => void loadStatus()}
              className="flex items-center gap-1.5 rounded-lg px-2 py-1 text-xs font-medium text-slate-500 transition hover:bg-slate-100 hover:text-slate-700"
            >
              <RefreshCw size={14} /> Ricontrolla
            </button>
          </div>

          <ul className="mb-8 grid grid-cols-2 gap-2">
            {checks.map(({ label, ok, detail }) => {
              const Icon = ok ? CheckCircle2 : XCircle;
              return (
                <li
                  key={label}
                  className={`rounded-xl border p-3 ${
                    ok
                      ? "border-emerald-100 bg-emerald-50/60"
                      : "border-amber-100 bg-amber-50/60"
                  }`}
                >
                  <span
                    className={`flex items-center gap-1.5 text-xs font-semibold ${
                      ok ? "text-emerald-800" : "text-amber-800"
                    }`}
                  >
                    <Icon size={14} /> {label}
                  </span>
                  <span className="mt-1 block text-[11px] leading-snug text-slate-500">
                    {detail}
                  </span>
                </li>
              );
            })}
          </ul>

          <h2 className="text-3xl font-semibold text-slate-900">
            Configura DocuSense
          </h2>
          <p className="mt-2 text-sm text-slate-500">
            Questo account sarà il proprietario dell&apos;installazione. Al termine
            la registrazione pubblica verrà disabilitata.
          </p>

          {error && (
            <div className="mt-6">
              <Alert
                variant="error"
                message={error}
                onClose={() => setError("")}
              />
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-8 space-y-5">
            <label className="block">
              <span className="mb-1.5 flex items-center gap-2 text-sm font-medium text-slate-700">
                <UserRound size={16} /> Nome
              </span>
              <input
                className="input w-full"
                value={fullName}
                onChange={(event) => setFullName(event.target.value)}
                placeholder="Il tuo nome"
                autoComplete="name"
              />
            </label>
            <label className="block">
              <span className="mb-1.5 flex items-center gap-2 text-sm font-medium text-slate-700">
                <Mail size={16} /> Email
              </span>
              <input
                className="input w-full"
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="nome@esempio.it"
                autoComplete="email"
                required
              />
            </label>
            <label className="block">
              <span className="mb-1.5 flex items-center gap-2 text-sm font-medium text-slate-700">
                <Lock size={16} /> Password
              </span>
              <input
                className="input w-full"
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                placeholder="Almeno 8 caratteri"
                autoComplete="new-password"
                required
              />
            </label>
            <label className="block">
              <span className="mb-1.5 flex items-center gap-2 text-sm font-medium text-slate-700">
                <ShieldCheck size={16} /> Conferma password
              </span>
              <input
                className="input w-full"
                type="password"
                value={confirmPassword}
                onChange={(event) => setConfirmPassword(event.target.value)}
                placeholder="Ripeti la password"
                autoComplete="new-password"
                required
              />
            </label>

            {!canCreate && (
              <p className="rounded-xl bg-amber-50 px-4 py-3 text-xs text-amber-800">
                Attendi che database e spazio siano disponibili prima di creare
                l&apos;account.
              </p>
            )}
            {canCreate && status && !status.models_ready && (
              <p className="rounded-xl bg-amber-50 px-4 py-3 text-xs text-amber-800">
                I modelli AI sono ancora in preparazione: puoi già creare
                l&apos;account e usarli appena saranno pronti.
              </p>
            )}

            <button
              type="submit"
              className="btn-primary w-full"
              disabled={busy || !canCreate}
            >
              {busy ? (
                <Spinner size={18} label="Creazione in corso…" />
              ) : (
                <>
                  Crea account e continua <ArrowRight size={17} />
                </>
              )}
            </button>
          </form>

          <p className="mt-8 text-center text-xs text-slate-400">
            I dati restano nel database locale di DocuSense.
          </p>
        </div>
      </section>
    </main>
  );
}
