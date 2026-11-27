"use client";

import { useCallback, useEffect, useState } from "react";
import { Link2, LockKeyhole, ShieldCheck, Trash2, UserRound } from "lucide-react";
import Alert from "@/components/Alert";
import SsoButtons from "@/components/SsoButtons";
import Spinner from "@/components/Spinner";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate } from "@/lib/format";
import type { UserIdentity } from "@/lib/types";

const providerNames: Record<string, string> = {
  local: "Email e password",
  google: "Google",
  github: "GitHub",
  oidc: "SSO aziendale",
};

function providerName(id: string): string {
  return providerNames[id] || id;
}

export default function ProfilePage() {
  const { user, refreshUser } = useAuth();
  const [identities, setIdentities] = useState<UserIdentity[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setIdentities(await api.auth.identities());
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Caricamento identità non riuscito.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function savePassword(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setNotice("");
    if (newPassword.length < 8) {
      setError("La nuova password deve contenere almeno 8 caratteri.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("Le due password non coincidono.");
      return;
    }
    setBusy(true);
    try {
      await api.auth.changePassword(currentPassword || undefined, newPassword);
      await refreshUser();
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setError("");
      setNotice("Password aggiornata correttamente.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Aggiornamento password non riuscito.");
    } finally {
      setBusy(false);
    }
  }

  async function unlink(provider: string) {
    setBusy(true);
    setNotice("");
    try {
      await api.auth.unlinkIdentity(provider);
      await Promise.all([load(), refreshUser()]);
      setError("");
      setNotice(`Accesso con ${providerName(provider)} rimosso.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Rimozione non riuscita.");
    } finally {
      setBusy(false);
    }
  }

  const canUnlink =
    Boolean(user?.has_password) || identities.length > 1;

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold tracking-tight text-slate-900">
          Profilo e accesso
        </h2>
        <p className="mt-1 text-sm text-slate-500">
          Gestisci le credenziali locali e i provider SSO collegati al tuo account.
        </p>
      </div>

      {error && <Alert variant="error" message={error} onClose={() => setError("")} />}
      {notice && <Alert variant="success" message={notice} onClose={() => setNotice("")} />}

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
        <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900">
          <UserRound size={18} className="text-brand-600" /> Account
        </h3>
        <dl className="mt-4 grid gap-4 sm:grid-cols-2">
          <div>
            <dt className="text-xs uppercase tracking-wide text-slate-400">Email</dt>
            <dd className="mt-1 text-sm text-slate-800">{user?.email}</dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wide text-slate-400">Nome</dt>
            <dd className="mt-1 text-sm text-slate-800">{user?.full_name || "—"}</dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wide text-slate-400">Ruolo</dt>
            <dd className="mt-1 text-sm text-slate-800">
              {user?.role === "admin" ? "Amministratore" : "Utente"}
            </dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wide text-slate-400">
              Ultimo accesso con
            </dt>
            <dd className="mt-1 text-sm text-slate-800">
              {providerName(user?.auth_provider || "local")}
            </dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wide text-slate-400">Password locale</dt>
            <dd className="mt-1 text-sm text-slate-800">
              {user?.has_password ? "Impostata" : "Non impostata"}
            </dd>
          </div>
          <div>
            <dt className="text-xs uppercase tracking-wide text-slate-400">Membro dal</dt>
            <dd className="mt-1 text-sm text-slate-800">
              {user?.created_at ? formatDate(user.created_at) : "—"}
            </dd>
          </div>
        </dl>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
        <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900">
          <LockKeyhole size={18} className="text-brand-600" />
          {user?.has_password ? "Cambia password" : "Imposta una password locale"}
        </h3>
        <p className="mt-1 text-xs text-slate-500">
          {user?.has_password
            ? "Inserisci la password attuale e la nuova password."
            : "Aggiungendo una password potrai accedere anche senza SSO."}
        </p>
        <form onSubmit={savePassword} className="mt-4 grid gap-4 sm:grid-cols-3" noValidate>
          {user?.has_password && (
            <div className="sm:col-span-3">
              <label htmlFor="current-password" className="mb-1.5 block text-sm text-slate-700">
                Password attuale
              </label>
              <input
                id="current-password"
                type="password"
                autoComplete="current-password"
                value={currentPassword}
                onChange={(event) => setCurrentPassword(event.target.value)}
                className="input-field"
                disabled={busy}
              />
            </div>
          )}
          <div>
            <label htmlFor="new-password" className="mb-1.5 block text-sm text-slate-700">
              Nuova password
            </label>
            <input
              id="new-password"
              type="password"
              autoComplete="new-password"
              value={newPassword}
              onChange={(event) => setNewPassword(event.target.value)}
              className="input-field"
              disabled={busy}
            />
          </div>
          <div>
            <label htmlFor="confirm-password" className="mb-1.5 block text-sm text-slate-700">
              Conferma password
            </label>
            <input
              id="confirm-password"
              type="password"
              autoComplete="new-password"
              value={confirmPassword}
              onChange={(event) => setConfirmPassword(event.target.value)}
              className="input-field"
              disabled={busy}
            />
          </div>
          <div className="flex items-end">
            <button type="submit" className="btn-primary w-full" disabled={busy}>
              {busy ? <Spinner size={18} label="Salvataggio…" /> : "Salva password"}
            </button>
          </div>
        </form>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
        <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900">
          <ShieldCheck size={18} className="text-brand-600" /> Identità SSO collegate
        </h3>
        <p className="mt-1 text-xs text-slate-500">
          Usa la stessa email verificata del provider per collegare l&apos;accesso.
        </p>

        {loading ? (
          <div className="mt-4 flex justify-center py-8">
            <Spinner label="Caricamento identità…" />
          </div>
        ) : identities.length === 0 ? (
          <p className="mt-4 text-sm text-slate-500">Nessun provider SSO collegato.</p>
        ) : (
          <ul className="mt-4 divide-y divide-slate-100">
            {identities.map((identity) => (
              <li key={identity.id} className="flex items-center gap-3 py-3">
                <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-50 text-brand-700">
                  <Link2 size={17} />
                </span>
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium text-slate-800">
                    {providerName(identity.provider)}
                  </p>
                  <p className="truncate text-xs text-slate-500">
                    {identity.email} · {formatDate(identity.created_at)}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => void unlink(identity.provider)}
                  disabled={busy || !canUnlink}
                  title={
                    canUnlink
                      ? "Rimuovi collegamento"
                      : "Imposta prima una password locale"
                  }
                  className="rounded-lg p-2 text-slate-400 transition hover:bg-red-50 hover:text-red-600 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  <Trash2 size={17} />
                </button>
              </li>
            ))}
          </ul>
        )}

        <SsoButtons prefix="Collega" />
      </section>
    </div>
  );
}
