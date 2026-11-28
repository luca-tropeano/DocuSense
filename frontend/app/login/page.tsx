"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  CheckCircle2,
  Eye,
  EyeOff,
  FileSearch,
  Lock,
  Mail,
  Network,
  ShieldCheck,
} from "lucide-react";
import Alert from "@/components/Alert";
import Spinner from "@/components/Spinner";
import SsoButtons from "@/components/SsoButtons";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { AppConfig } from "@/lib/types";

export default function LoginPage() {
  const router = useRouter();
  const { login, loading: authLoading } = useAuth();
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    api.config.get().then(setConfig).catch(() => undefined);
  }, []);

  function validate(): string | null {
    if (!email.trim()) return "Inserisci il tuo indirizzo email.";
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim()))
      return "Inserisci un indirizzo email valido.";
    if (!password) return "Inserisci la password.";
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
      await login(email.trim(), password);
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Accesso non riuscito.");
    } finally {
      setSubmitting(false);
    }
  }

  const busy = submitting || authLoading;

  return (
    <main className="flex min-h-screen bg-slate-50">
      {/* Branding panel */}
      <section className="relative hidden w-1/2 flex-col justify-between overflow-hidden bg-slate-900 p-12 text-white lg:flex">
        <div className="pointer-events-none absolute -right-24 -top-24 h-96 w-96 rounded-full bg-brand-500/20 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-32 -left-20 h-96 w-96 rounded-full bg-indigo-400/10 blur-3xl" />

        <div className="relative flex items-center gap-3">
          <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-500 shadow-lg shadow-brand-900/40">
            <Network size={24} />
          </span>
          <span className="text-xl font-bold tracking-tight">DocuSense</span>
        </div>

        <div className="relative max-w-lg">
          <h1 className="text-4xl font-semibold leading-tight tracking-tight">
            Le risposte che cerchi,
            <span className="block text-brand-300">dentro i tuoi appunti e libri.</span>
          </h1>
          <p className="mt-5 text-base leading-relaxed text-slate-300">
            Carica PDF, Word ed Excel. DocuSense prepara i tuoi materiali e risponde
            alle tue domande con citazioni puntuali alla pagina o al paragrafo.
          </p>
          <ul className="mt-10 space-y-4">
            {[
              { icon: FileSearch, text: "Cerca in tutti gli appunti e le dispense" },
              { icon: CheckCircle2, text: "Risposte con fonti verificabili" },
              { icon: ShieldCheck, text: "I tuoi materiali restano privati" },
            ].map(({ icon: Icon, text }) => (
              <li key={text} className="flex items-center gap-3 text-sm text-slate-200">
                <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-white/10">
                  <Icon size={17} className="text-brand-300" />
                </span>
                {text}
              </li>
            ))}
          </ul>
        </div>

        <p className="relative text-xs text-slate-500">
          © {new Date().getFullYear()} DocuSense · Studia con le fonti sempre a portata di mano
        </p>
      </section>

      {/* Form panel */}
      <section className="flex w-full items-center justify-center px-6 py-12 lg:w-1/2">
        <div className="w-full max-w-md">
          <div className="mb-8 flex items-center gap-2 lg:hidden">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-600 text-white">
              <Network size={22} />
            </span>
            <span className="text-lg font-bold text-slate-900">DocuSense</span>
          </div>

          <h2 className="text-3xl font-semibold tracking-tight text-slate-900">
            Bentornato
          </h2>
          <p className="mt-2 text-sm text-slate-500">
            Accedi per continuare a esplorare i tuoi documenti.
          </p>

          <form
            onSubmit={handleSubmit}
            className="mt-8 space-y-5"
            noValidate
          >
            {error && <Alert variant="error" message={error} onClose={() => setError("")} />}

            <div>
              <label
                htmlFor="email"
                className="mb-1.5 block text-sm font-medium text-slate-700"
              >
                Email
              </label>
              <div className="relative">
                <Mail
                  size={18}
                  className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400"
                />
                <input
                  id="email"
                  name="email"
                  type="email"
                  autoComplete="email"
                  placeholder="nome@azienda.it"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="input-field pl-11"
                  disabled={busy}
                />
              </div>
            </div>

            <div>
              <label
                htmlFor="password"
                className="mb-1.5 block text-sm font-medium text-slate-700"
              >
                Password
              </label>
              <div className="relative">
                <Lock
                  size={18}
                  className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400"
                />
                <input
                  id="password"
                  name="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  placeholder="••••••••"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="input-field pl-11 pr-11"
                  disabled={busy}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((value) => !value)}
                  aria-label={showPassword ? "Nascondi password" : "Mostra password"}
                  className="absolute right-3 top-1/2 -translate-y-1/2 rounded-md p-1 text-slate-400 transition hover:text-slate-600"
                >
                  {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
            </div>

            <button type="submit" className="btn-primary w-full" disabled={busy}>
              {busy ? (
                <Spinner size={18} label="Accesso in corso…" />
              ) : (
                <>
                  Accedi <ArrowRight size={17} />
                </>
              )}
            </button>
          </form>

          <SsoButtons />

          {config?.setup_required ? (
            <p className="mt-8 text-center text-sm text-slate-500">
              Prima configurazione?{" "}
              <Link
                href="/setup"
                className="font-semibold text-brand-600 hover:text-brand-700 hover:underline"
              >
                Configura DocuSense
              </Link>
            </p>
          ) : config?.app_mode !== "single_user" ? (
            <p className="mt-8 text-center text-sm text-slate-500">
              Non hai ancora un account?{" "}
              <Link
                href="/register"
                className="font-semibold text-brand-600 hover:text-brand-700 hover:underline"
              >
                Registrati
              </Link>
            </p>
          ) : null}
        </div>
      </section>
    </main>
  );
}
