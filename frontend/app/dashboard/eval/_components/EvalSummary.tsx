"use client";

import { scorePercent } from "@/lib/format";
import type { EvalMetrics } from "@/lib/types";

type Props = {
  metrics: EvalMetrics;
  maxDay: number;
};

export default function EvalSummary({ metrics, maxDay }: Props) {
  const cards = [
    { label: "Risposte valutate", value: String(metrics.total) },
    { label: "Con citazioni", value: scorePercent(metrics.citation_rate) },
    { label: "Senza risposta", value: scorePercent(metrics.no_answer_rate) },
    { label: "Supporto medio", value: scorePercent(metrics.avg_support_score) },
  ];

  return (
    <>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {cards.map((card) => (
          <div
            key={card.label}
            className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card"
          >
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
            <h3 className="text-base font-semibold text-slate-900">
              Andamento giornaliero
            </h3>
            <p className="mt-0.5 text-xs text-slate-500">
              Ultimi 14 giorni con risposte registrate
            </p>
          </div>
          <div className="flex items-center gap-4 text-xs text-slate-500">
            <span>
              Lunghezza media: {Math.round(metrics.avg_answer_length)} caratteri
            </span>
            <span>
              Feedback medio:{" "}
              {metrics.avg_feedback === null ? "—" : metrics.avg_feedback.toFixed(2)}
            </span>
          </div>
        </div>
        {metrics.by_day.length === 0 ? (
          <p className="mt-6 text-sm text-slate-500">
            Nessuna risposta registrata finora. Usa la chat per generare le prime
            metriche.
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
    </>
  );
}
