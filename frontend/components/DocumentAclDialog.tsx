"use client";

import { useCallback, useEffect, useState } from "react";
import { KeyRound, Trash2, X } from "lucide-react";
import Alert from "@/components/Alert";
import Spinner from "@/components/Spinner";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/format";
import type { AclEntry, Document } from "@/lib/types";

export default function DocumentAclDialog({
  document: doc,
  onClose,
}: {
  document: Document;
  onClose: () => void;
}) {
  const [entries, setEntries] = useState<AclEntry[]>([]);
  const [email, setEmail] = useState("");
  const [permission, setPermission] = useState<"read" | "write">("read");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      setEntries(await api.documents.acl(doc.id));
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Caricamento permessi non riuscito.");
    } finally {
      setLoading(false);
    }
  }, [doc.id]);

  useEffect(() => {
    void load();
  }, [load]);

  async function grant(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!email.trim() || busy) return;
    setBusy(true);
    try {
      await api.documents.grantAcl(doc.id, email.trim(), permission);
      setEmail("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Non è stato possibile concedere il permesso.");
    } finally {
      setBusy(false);
    }
  }

  async function revoke(entry: AclEntry) {
    if (busy) return;
    setBusy(true);
    try {
      await api.documents.revokeAcl(doc.id, entry.user_id);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Non è stato possibile rimuovere il permesso.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
      <div className="w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-6 shadow-xl">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h3 className="text-lg font-semibold text-slate-900">Permessi di accesso</h3>
            <p className="mt-1 truncate text-sm text-slate-500" title={doc.filename}>
              {doc.filename}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Chiudi"
            className="rounded-lg p-2 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
          >
            <X size={18} />
          </button>
        </div>

        {error && <Alert variant="error" message={error} className="mt-4" />}

        <form onSubmit={grant} className="mt-5 flex flex-col gap-2 sm:flex-row">
          <input
            type="email"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            placeholder="Email dell'utente"
            className="input-field flex-1"
          />
          <select
            value={permission}
            onChange={(event) => setPermission(event.target.value as "read" | "write")}
            className="input-field sm:w-32"
            aria-label="Tipo di permesso"
          >
            <option value="read">Lettura</option>
            <option value="write">Scrittura</option>
          </select>
          <button type="submit" disabled={busy} className="btn-primary">
            Condividi
          </button>
        </form>

        <div className="mt-6">
          <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Utenti autorizzati
          </h4>
          {loading ? (
            <div className="py-8 text-center">
              <Spinner label="Caricamento permessi…" />
            </div>
          ) : entries.length === 0 ? (
            <p className="mt-3 text-sm text-slate-500">
              Nessun permesso aggiuntivo. Il proprietario e i membri del progetto hanno già accesso.
            </p>
          ) : (
            <ul className="mt-3 divide-y divide-slate-100">
              {entries.map((entry) => (
                <li key={entry.id} className="flex items-center justify-between gap-3 py-3">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-slate-800">
                      {entry.full_name || entry.email}
                    </p>
                    <p className="truncate text-xs text-slate-500">
                      {entry.email} · dal {formatDate(entry.created_at)}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <span className="flex items-center gap-1 rounded-md bg-brand-50 px-2 py-1 text-xs font-medium text-brand-700">
                      <KeyRound size={12} />
                      {entry.permission === "write" ? "Scrittura" : "Lettura"}
                    </span>
                    <button
                      type="button"
                      onClick={() => void revoke(entry)}
                      disabled={busy}
                      aria-label={`Rimuovi permesso di ${entry.email}`}
                      className="rounded-lg p-2 text-slate-400 transition hover:bg-red-50 hover:text-red-600 disabled:opacity-50"
                    >
                      <Trash2 size={16} />
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
