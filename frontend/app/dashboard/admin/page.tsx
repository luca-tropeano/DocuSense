"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  FileStack,
  KeyRound,
  Layers3,
  Plus,
  ShieldCheck,
  Trash2,
  UserCheck,
  Users,
  UserX,
} from "lucide-react";
import Alert from "@/components/Alert";
import Spinner from "@/components/Spinner";
import StatCard from "@/components/StatCard";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { useAuth } from "@/lib/auth";
import type { AdminStats, Role, User } from "@/lib/types";

const providerNames: Record<string, string> = {
  local: "Password",
  google: "Google",
  github: "GitHub",
  oidc: "SSO",
};

function accessLabel(item: User): string {
  const base = providerNames[item.auth_provider || "local"] || "Password";
  const extra = (item.linked_providers || []).filter(
    (provider) => provider !== item.auth_provider,
  );
  return extra.length ? `${base} + ${extra.length} SSO` : base;
}

export default function AdminPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();
  const [stats, setStats] = useState<AdminStats | null>(null);
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);
  const [notice, setNotice] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [newEmail, setNewEmail] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newName, setNewName] = useState("");
  const [newRole, setNewRole] = useState<Role>("user");
  const [creating, setCreating] = useState(false);

  useEffect(() => {
    if (!authLoading && user?.role !== "admin") router.replace("/dashboard");
  }, [authLoading, user, router]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [statsData, usersData] = await Promise.all([
        api.admin.stats(),
        api.admin.listUsers(),
      ]);
      setStats(statsData);
      setUsers(usersData);
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Caricamento dati non riuscito.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!authLoading && user?.role === "admin") void load();
  }, [authLoading, user, load]);

  async function updateUser(id: string, payload: { role?: Role; is_active?: boolean }) {
    setBusyId(id);
    setNotice(null);
    try {
      const updated = await api.admin.updateUser(id, payload);
      setUsers((current) => current.map((item) => (item.id === id ? updated : item)));
      setNotice({
        type: "success",
        text: `Utente “${updated.email}” aggiornato.`,
      });
      void load();
    } catch (err) {
      setNotice({
        type: "error",
        text: err instanceof Error ? err.message : "Aggiornamento non riuscito.",
      });
    } finally {
      setBusyId(null);
    }
  }

  async function deleteUser(target: User) {
    if (!window.confirm(`Eliminare definitivamente l'utente “${target.email}”?`)) return;
    setBusyId(target.id);
    try {
      await api.admin.deleteUser(target.id);
      setUsers((current) => current.filter((item) => item.id !== target.id));
      setNotice({
        type: "success",
        text: `Utente “${target.email}” eliminato.`,
      });
      void load();
    } catch (err) {
      setNotice({
        type: "error",
        text: err instanceof Error ? err.message : "Eliminazione non riuscita.",
      });
    } finally {
      setBusyId(null);
    }
  }

  async function createUser(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setNotice(null);
    if (newPassword.length < 8) {
      setNotice({ type: "error", text: "La password deve contenere almeno 8 caratteri." });
      return;
    }
    setCreating(true);
    try {
      const created = await api.admin.createUser({
        email: newEmail.trim(),
        password: newPassword,
        full_name: newName.trim() || undefined,
        role: newRole,
      });
      setNewEmail("");
      setNewPassword("");
      setNewName("");
      setNewRole("user");
      setShowCreate(false);
      setNotice({
        type: "success",
        text: `Utente “${created.email}” creato.`,
      });
      void load();
    } catch (err) {
      setNotice({
        type: "error",
        text: err instanceof Error ? err.message : "Creazione utente non riuscita.",
      });
    } finally {
      setCreating(false);
    }
  }

  if (authLoading || user?.role !== "admin") {
    return (
      <div className="flex items-center justify-center py-20">
        <Spinner label="Verifica permessi…" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold tracking-tight text-slate-900">
          Gestione utenti
        </h2>
        <p className="mt-1 text-sm text-slate-500">
          Amministra gli account e consulta le statistiche della piattaforma.
        </p>
      </div>

      {error && <Alert variant="error" message={error} onClose={() => setError("")} />}
      {notice && (
        <Alert
          variant={notice.type}
          message={notice.text}
          onClose={() => setNotice(null)}
        />
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Utenti" value={stats?.users ?? "—"} icon={Users} />
        <StatCard label="Documenti" value={stats?.documents ?? "—"} icon={FileStack} tone="slate" />
        <StatCard label="Chunk indicizzati" value={stats?.chunks ?? "—"} icon={Layers3} tone="brand" />
        <StatCard
          label="Amministratori"
          value={users.filter((item) => item.role === "admin").length}
          icon={ShieldCheck}
          tone="emerald"
        />
      </div>

      {stats && (
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
            <h3 className="text-sm font-semibold text-slate-800">Documenti per stato</h3>
            <div className="mt-4 flex flex-wrap gap-2">
              {Object.entries(stats.by_status).length === 0 ? (
                <p className="text-xs text-slate-500">Nessun dato disponibile.</p>
              ) : (
                Object.entries(stats.by_status).map(([status, count]) => (
                  <span key={status} className="rounded-lg bg-slate-100 px-3 py-1.5 text-xs text-slate-700">
                    <span className="font-semibold">{count}</span> {status}
                  </span>
                ))
              )}
            </div>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
            <h3 className="text-sm font-semibold text-slate-800">Documenti per tipo</h3>
            <div className="mt-4 flex flex-wrap gap-2">
              {Object.entries(stats.by_type).length === 0 ? (
                <p className="text-xs text-slate-500">Nessun dato disponibile.</p>
              ) : (
                Object.entries(stats.by_type).map(([type, count]) => (
                  <span key={type} className="rounded-lg bg-brand-50 px-3 py-1.5 text-xs text-brand-700">
                    <span className="font-semibold">{count}</span> {type.toUpperCase()}
                  </span>
                ))
              )}
            </div>
          </div>
        </div>
      )}

      <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-card">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-4 sm:px-6">
          <div>
            <h3 className="text-base font-semibold text-slate-900">Account</h3>
            <p className="mt-0.5 text-xs text-slate-500">
              {users.length} {users.length === 1 ? "utente registrato" : "utenti registrati"}
            </p>
          </div>
          <button
            type="button"
            onClick={() => setShowCreate((value) => !value)}
            className="btn-ghost inline-flex items-center gap-2 text-sm"
          >
            {showCreate ? "Chiudi" : <><Plus size={16} /> Nuovo utente</>}
          </button>
        </div>

        {showCreate && (
          <form
            onSubmit={createUser}
            className="grid gap-4 border-b border-slate-200 bg-slate-50/60 px-5 py-5 sm:grid-cols-2 sm:px-6"
            noValidate
          >
            <div>
              <label htmlFor="new-email" className="mb-1.5 block text-sm text-slate-700">
                Email
              </label>
              <input
                id="new-email"
                type="email"
                required
                value={newEmail}
                onChange={(event) => setNewEmail(event.target.value)}
                className="input-field"
                disabled={creating}
              />
            </div>
            <div>
              <label htmlFor="new-name" className="mb-1.5 block text-sm text-slate-700">
                Nome <span className="font-normal text-slate-400">(facoltativo)</span>
              </label>
              <input
                id="new-name"
                type="text"
                value={newName}
                onChange={(event) => setNewName(event.target.value)}
                className="input-field"
                disabled={creating}
              />
            </div>
            <div>
              <label htmlFor="new-password" className="mb-1.5 block text-sm text-slate-700">
                Password iniziale
              </label>
              <input
                id="new-password"
                type="password"
                required
                minLength={8}
                value={newPassword}
                onChange={(event) => setNewPassword(event.target.value)}
                className="input-field"
                disabled={creating}
              />
            </div>
            <div>
              <label htmlFor="new-role" className="mb-1.5 block text-sm text-slate-700">
                Ruolo
              </label>
              <select
                id="new-role"
                value={newRole}
                onChange={(event) => setNewRole(event.target.value as Role)}
                className="input-field"
                disabled={creating}
              >
                <option value="user">Utente</option>
                <option value="admin">Amministratore</option>
              </select>
            </div>
            <div className="sm:col-span-2">
              <button type="submit" className="btn-primary w-full sm:w-auto" disabled={creating}>
                {creating ? <Spinner size={18} label="Creazione…" /> : "Crea utente"}
              </button>
            </div>
          </form>
        )}

        {loading ? (
          <div className="flex justify-center py-16">
            <Spinner label="Caricamento utenti…" />
          </div>
        ) : users.length === 0 ? (
          <div className="flex flex-col items-center px-6 py-16 text-center">
            <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-slate-100 text-slate-400">
              <Users size={26} />
            </span>
            <h4 className="mt-4 text-base font-semibold text-slate-800">
              Nessun utente trovato
            </h4>
            <p className="mt-1 text-sm text-slate-500">
              Gli account registrati compariranno qui.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-sm">
              <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3 sm:px-6">Email</th>
                  <th className="px-4 py-3">Nome</th>
                  <th className="px-4 py-3">Accesso</th>
                  <th className="px-4 py-3">Ruolo</th>
                  <th className="px-4 py-3">Stato</th>
                  <th className="px-4 py-3">Registrato il</th>
                  <th className="px-4 py-3 text-right">Azioni</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {users.map((item) => (
                  <tr key={item.id} className="transition hover:bg-slate-50/70">
                    <td className="px-5 py-3.5 font-medium text-slate-800 sm:px-6">
                      {item.email}
                    </td>
                    <td className="px-4 py-3.5 text-slate-600">
                      {item.full_name || "—"}
                    </td>
                    <td className="px-4 py-3.5">
                      <span className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-700">
                        <KeyRound size={12} /> {accessLabel(item)}
                      </span>
                    </td>
                    <td className="px-4 py-3.5">
                      <select
                        value={item.role}
                        aria-label={`Ruolo di ${item.email}`}
                        disabled={busyId === item.id || item.id === user?.id}
                        onChange={(event) =>
                          void updateUser(item.id, {
                            role: event.target.value as Role,
                          })
                        }
                        className={`rounded-lg border px-2.5 py-1.5 text-xs font-semibold outline-none transition focus:ring-2 focus:ring-brand-100 disabled:opacity-60 ${
                          item.role === "admin"
                            ? "border-brand-200 bg-brand-50 text-brand-700"
                            : "border-slate-200 bg-slate-50 text-slate-600"
                        }`}
                      >
                        <option value="user">Utente</option>
                        <option value="admin">Admin</option>
                      </select>
                    </td>
                    <td className="px-4 py-3.5">
                      <button
                        type="button"
                        disabled={busyId === item.id || item.id === user?.id}
                        onClick={() =>
                          void updateUser(item.id, { is_active: !item.is_active })
                        }
                        title={item.is_active ? "Disattiva utente" : "Attiva utente"}
                        className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ring-1 ring-inset transition disabled:cursor-not-allowed disabled:opacity-60 ${
                          item.is_active
                            ? "bg-emerald-50 text-emerald-700 ring-emerald-200 hover:bg-emerald-100"
                            : "bg-red-50 text-red-700 ring-red-200 hover:bg-red-100"
                        }`}
                      >
                        {item.is_active ? <UserCheck size={13} /> : <UserX size={13} />}
                        {item.is_active ? "Attivo" : "Disattivo"}
                      </button>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3.5 text-slate-500">
                      {formatDate(item.created_at)}
                    </td>
                    <td className="px-4 py-3.5 text-right">
                      <button
                        type="button"
                        onClick={() => void deleteUser(item)}
                        disabled={busyId === item.id || item.id === user?.id}
                        aria-label={`Elimina ${item.email}`}
                        title="Elimina utente"
                        className="rounded-lg p-2 text-slate-400 transition hover:bg-red-50 hover:text-red-600 disabled:cursor-not-allowed disabled:opacity-40"
                      >
                        {busyId === item.id ? <Spinner size={16} /> : <Trash2 size={17} />}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
