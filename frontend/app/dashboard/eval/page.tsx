"use client";

import { useCallback, useEffect, useState } from "react";
import { Target } from "lucide-react";
import Alert from "@/components/Alert";
import Spinner from "@/components/Spinner";
import { api } from "@/lib/api";
import { formatDate, scorePercent } from "@/lib/format";
import type { EvalEvent, EvalMetrics } from "@/lib/types";

export default function EvalPage() {
  const [metrics, setMetrics] = useState<EvalMetrics | null>(null);
  const [events, setEvents] = useState<EvalEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [m, e] = await Promise.all([api.eval.metrics(), api.eval.events()]);
      setMetrics(m);
      setEvents(e);
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Metriche non disponibili.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const maxDay = Math.max(1, ...(metrics?.by_day.map((item) => item.total) ?? [1]));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold tracking-tight text-slate-900">Qualità RAG</h2>
          <p className="mt-1 text-sm text-slate-500">
            Metriche calcolate sulle risposte generate: citazioni, supporto delle fonti e
            giudizi degli utenti.
          </p>
        </div>
        <button type="button" onClick={() => void load()} className="btn-ghost" disabled={loading}>
          Aggiorna
        </button>
      </div>

      {error && <Alert variant="error" message={error} onClose={() => setError("")} />}

      {loading ? (
        <div className="flex items-center justify-center rounded-2xl border border-slate-200 bg-white py-16">
          <Spinner label="Caricamento metriche…" />
        </div>
      ) : metrics && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {[
              { label: "Risposte valutate", value: String(metrics.total) },
              { label: "Con citazioni", value: scorePercent(metrics.citation_rate) },
              { label: "Senza risposta", value: scorePercent(metrics.no_answer_rate) },
              { label: "Supporto medio", value: scorePercent(metrics.avg_support_score) },
            ].map((card) => (
              <div key={card.label} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  {card.label}
                </p>
                <p className="mt-2 text-2xl font-semibold text-slate-900">{card.value}</p>
              </div>
            ))}
          </div>

          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="text-base font-semibold text-slate-900">Andamento giornaliero</h3>
                <p className="mt-0.5 text-xs text-slate-500">Ultimi 14 giorni con risposte registrate</p>
              </div>
              <div className="flex items-center gap-4 text-xs text-slate-500">
                <span>Lunghezza media: {Math.round(metrics.avg_answer_length)} caratteri</span>
                <span>
                  Feedback medio:{" "}
                  {metrics.avg_feedback === null ? "—" : metrics.avg_feedback.toFixed(2)}
                </span>
              </div>
            </div>
            {metrics.by_day.length === 0 ? (
              <p className="mt-6 text-sm text-slate-500">
                Nessuna risposta registrata finora. Usa la chat per generare le prime metriche.
              </p>
            ) : (
              <div className="mt-6 flex h-40 items-end gap-2">
                {metrics.by_day.map((item) => (
                  <div key={item.day} className="flex h-full flex-1 flex-col justify-end gap-1">
                    <span className="text-center text-[10px] font-semibold text-slate-600">
                      {item.total}
                    </span>
                    <div
                      className="w-full rounded-t-md bg-brand-500 transition-all"
                      style={{ height: `${Math.max(4, (item.total / maxDay) * 100)}%` }}
                      title={`${item.day}: ${item.total} risposte · supporto ${scorePercent(item.support_score)}`}
                    />
                    <span className="truncate text-center text-[9px] text-slate-400">
                      {item.day.slice(5)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-card">
            <div className="border-b border-slate-200 px-5 py-4 sm:px-6">
              <h3 className="text-base font-semibold text-slate-900">Risposte recenti</h3>
              <p className="mt-0.5 text-xs text-slate-500">
                Ogni riga mostra la qualità della risposta e delle citazioni usate.
              </p>
            </div>
            {events.length === 0 ? (
              <div className="flex flex-col items-center px-6 py-14 text-center">
                <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-slate-100 text-slate-400">
                  <Target size={26} />
                </span>
                <p className="mt-4 font-semibold text-slate-800">Nessuna valutazione</p>
                <p className="mt-1 text-sm text-slate-500">
                  Le risposte della chat compariranno qui con le relative metriche.
                </p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[760px] text-left text-sm">
                  <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                    <tr>
                      <th className="px-5 py-3 font-semibold sm:px-6">Domanda</th>
                      <th className="px-4 py-3 font-semibold">Risposta</th>
                      <th className="px-4 py-3 font-semibold">Fonti</th>
                      <th className="px-4 py-3 font-semibold">Supporto</th>
                      <th className="px-4 py-3 font-semibold">Feedback</th>
                      <th className="px-4 py-3 font-semibold">Quando</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {events.map((event) => (
                      <tr key={event.id} className="transition hover:bg-slate-50/70">
                        <td className="max-w-[240px] px-5 py-3.5 sm:px-6">
                          <p className="truncate font-medium text-slate-800" title={event.question}>
                            {event.question}
                          </p>
                        </td>
                        <td className="max-w-[300px] px-4 py-3.5 text-slate-600">
                          <p className="truncate" title={event.answer}>{event.answer}</p>
                        </td>
                        <td className="px-4 py-3.5 text-slate-600">
                          {event.citation_count}/{event.retrieved_count}
                        </td>
                        <td className="px-4 py-3.5">
                          <span
                            className={`rounded-md px-2 py-1 text-xs font-semibold ${
                              event.support_score >= 0.5
                                ? "bg-emerald-50 text-emerald-700"
                                : "bg-amber-50 text-amber-700"
                            }`}
                          >
                            {scorePercent(event.support_score)}
                          </span>
                        </td>
                        <td className="px-4 py-3.5 text-slate-600">
                          {event.feedback_rating === null
                            ? "—"
                            : event.feedback_rating > 0
                              ? "Utile"
                              : "Non utile"}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3.5 text-xs text-slate-500">
                          {formatDate(event.created_at)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
