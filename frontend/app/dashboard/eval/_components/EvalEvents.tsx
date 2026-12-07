"use client";

import { Target } from "lucide-react";
import { formatDate, scorePercent } from "@/lib/format";
import type { EvalEvent } from "@/lib/types";

type Props = {
  events: EvalEvent[];
};

export default function EvalEvents({ events }: Props) {
  return (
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
                    <p className="truncate" title={event.answer}>
                      {event.answer}
                    </p>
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
  );
}
