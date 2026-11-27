"use client";

import { useCallback, useEffect, useState } from "react";
import { History } from "lucide-react";
import Alert from "@/components/Alert";
import Spinner from "@/components/Spinner";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/format";
import type { AuditEvent } from "@/lib/types";

const actionLabels: Record<string, string> = {
  "auth.register": "Registrazione",
  "auth.login": "Accesso",
  "document.upload": "Caricamento documento",
  "document.read": "Lettura documento",
  "document.download": "Download documento",
  "document.rename": "Rinomina documento",
  "document.delete": "Eliminazione documento",
  "document.restore": "Ripristino versione",
  "document.security.acknowledge": "Revisione sicurezza confermata",
  "document.acl.grant": "Permesso concesso",
  "document.acl.revoke": "Permesso revocato",
  "chat.message": "Messaggio chat",
  "admin.user.create": "Utente creato",
  "admin.user.update": "Utente aggiornato",
  "admin.user.delete": "Utente eliminato",
};

export default function AuditPage() {
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setEvents(await api.audit.events());
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Audit log non disponibile.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold tracking-tight text-slate-900">Audit log</h2>
          <p className="mt-1 text-sm text-slate-500">
            {`Registro delle azioni recenti. Gli amministratori vedono l'attività di tutti gli utenti.`}
          </p>
        </div>
        <button type="button" onClick={() => void load()} className="btn-ghost" disabled={loading}>
          Aggiorna
        </button>
      </div>

      {error && <Alert variant="error" message={error} onClose={() => setError("")} />}

      <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-card">
        {loading ? (
          <div className="flex items-center justify-center py-16">
            <Spinner label="Caricamento eventi…" />
          </div>
        ) : events.length === 0 ? (
          <div className="flex flex-col items-center px-6 py-16 text-center">
            <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-slate-100 text-slate-400">
              <History size={26} />
            </span>
            <p className="mt-4 font-semibold text-slate-800">Nessun evento registrato</p>
            <p className="mt-1 text-sm text-slate-500">
              Le azioni compiute nell&apos;applicazione compariranno qui.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3 font-semibold sm:px-6">Quando</th>
                  <th className="px-4 py-3 font-semibold">Utente</th>
                  <th className="px-4 py-3 font-semibold">Azione</th>
                  <th className="px-4 py-3 font-semibold">Dettagli</th>
                  <th className="px-4 py-3 font-semibold">Indirizzo IP</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {events.map((event) => (
                  <tr key={event.id} className="transition hover:bg-slate-50/70">
                    <td className="whitespace-nowrap px-5 py-3.5 text-slate-600 sm:px-6">
                      {formatDate(event.created_at)}
                    </td>
                    <td className="px-4 py-3.5 font-medium text-slate-800">{event.actor_email}</td>
                    <td className="px-4 py-3.5">
                      <span className="rounded-md bg-brand-50 px-2 py-1 text-xs font-semibold text-brand-700">
                        {actionLabels[event.action] || event.action}
                      </span>
                    </td>
                    <td className="max-w-[340px] px-4 py-3.5 text-xs text-slate-500">
                      {event.detail && Object.keys(event.detail).length > 0
                        ? JSON.stringify(event.detail)
                        : "—"}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3.5 text-xs text-slate-500">
                      {event.ip_address || "—"}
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
