"use client";

import { useCallback, useEffect, useState } from "react";
import { Target } from "lucide-react";
import Alert from "@/components/Alert";
import Spinner from "@/components/Spinner";
import { api } from "@/lib/api";
import { formatDate, scorePercent } from "@/lib/format";
import type {
  Document,
  EvalCase,
  EvalCompare,
  EvalEvent,
  EvalMetrics,
  EvalRun,
  JobProgress,
} from "@/lib/types";

const METRIC_COLUMNS = [
  { key: "recall_at_k", label: "Recall@K" },
  { key: "mrr", label: "MRR" },
  { key: "ndcg_at_k", label: "NDCG@K" },
  { key: "citation_precision", label: "Citation precision" },
  { key: "faithfulness", label: "Faithfulness" },
  { key: "answer_relevancy", label: "Answer relevancy" },
  { key: "abstention_accuracy", label: "Abstention" },
];

export default function EvalPage() {
  const [metrics, setMetrics] = useState<EvalMetrics | null>(null);
  const [events, setEvents] = useState<EvalEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [cases, setCases] = useState<EvalCase[]>([]);
  const [runs, setRuns] = useState<EvalRun[]>([]);
  const [documents, setDocuments] = useState<Document[]>([]);
  const [group, setGroup] = useState("generale");
  const [genDoc, setGenDoc] = useState("");
  const [genCount, setGenCount] = useState(20);
  const [newQuestion, setNewQuestion] = useState("");
  const [newAnswer, setNewAnswer] = useState("");
  const [newUnanswerable, setNewUnanswerable] = useState(false);
  const [runLabel, setRunLabel] = useState("");
  const [runMode, setRunMode] = useState<"vector" | "hybrid" | "rerank">("hybrid");
  const [runTopK, setRunTopK] = useState(5);
  const [selected, setSelected] = useState<string[]>([]);
  const [comparison, setComparison] = useState<EvalCompare | null>(null);
  const [job, setJob] = useState<JobProgress | null>(null);
  const [regError, setRegError] = useState("");
  const [busy, setBusy] = useState(false);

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

  const loadRegression = useCallback(async () => {
    try {
      const [c, r, d] = await Promise.all([
        api.eval.cases(group),
        api.eval.runs(),
        api.documents.list(),
      ]);
      setCases(c);
      setRuns(r);
      setDocuments(d.filter((item) => item.status === "ready"));
      setRegError("");
    } catch (err) {
      setRegError(err instanceof Error ? err.message : "Dataset non disponibile.");
    }
  }, [group]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    void loadRegression();
  }, [loadRegression]);

  const pollJob = useCallback(
    async (jobId: string) => {
      for (let attempt = 0; attempt < 400; attempt += 1) {
        const progress = await api.jobs.get(jobId);
        setJob(progress);
        if (progress.status === "done" || progress.status === "failed") {
          if (progress.status === "failed") {
            setRegError(progress.error || "Operazione non riuscita.");
          }
          await loadRegression();
          return;
        }
        await new Promise((resolve) => setTimeout(resolve, 1200));
      }
      setRegError("Tempo limite durante l'elaborazione del benchmark.");
    },
    [loadRegression],
  );

  const handleGenerate = async () => {
    if (!genDoc) {
      setRegError("Seleziona un documento indicizzato.");
      return;
    }
    setBusy(true);
    try {
      const created = await api.eval.generateCases(genDoc, genCount, group);
      await pollJob(created.id);
    } catch (err) {
      setRegError(err instanceof Error ? err.message : "Generazione non riuscita.");
    } finally {
      setBusy(false);
    }
  };

  const handleAddCase = async () => {
    if (newQuestion.trim().length < 3) {
      setRegError("Inserisci una domanda di almeno 3 caratteri.");
      return;
    }
    setBusy(true);
    try {
      await api.eval.createCase({
        question: newQuestion.trim(),
        expected_answer: newUnanswerable ? null : newAnswer.trim() || null,
        is_unanswerable: newUnanswerable,
        group_name: group,
      });
      setNewQuestion("");
      setNewAnswer("");
      setNewUnanswerable(false);
      await loadRegression();
    } catch (err) {
      setRegError(err instanceof Error ? err.message : "Caso non salvato.");
    } finally {
      setBusy(false);
    }
  };

  const handleRun = async () => {
    if (!runLabel.trim()) {
      setRegError("Assegna un'etichetta al benchmark, ad esempio «RAG v2».");
      return;
    }
    setBusy(true);
    setComparison(null);
    try {
      const created = await api.eval.startRun({
        label: runLabel.trim(),
        mode: runMode,
        top_k: runTopK,
        group_name: group,
      });
      setRunLabel("");
      await pollJob(created.id);
    } catch (err) {
      setRegError(err instanceof Error ? err.message : "Benchmark non avviato.");
    } finally {
      setBusy(false);
    }
  };

  const handleCompare = async () => {
    if (selected.length !== 2) return;
    setBusy(true);
    try {
      setComparison(await api.eval.compareRuns(selected[0], selected[1]));
    } catch (err) {
      setRegError(err instanceof Error ? err.message : "Confronto non disponibile.");
    } finally {
      setBusy(false);
    }
  };

  const toggleRun = (id: string) => {
    setSelected((previous) =>
      previous.includes(id)
        ? previous.filter((item) => item !== id)
        : [...previous, id].slice(-2),
    );
  };

  const maxDay = Math.max(1, ...(metrics?.by_day.map((item) => item.total) ?? [1]));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold tracking-tight text-slate-900">Qualità RAG</h2>
          <p className="mt-1 text-sm text-slate-500">
            Metriche sulle risposte generate e regression testing della pipeline di retrieval.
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
      ) : (
        <>
          {metrics && (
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
            </>
          )}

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

          {/* Regression testing */}
          {regError && <Alert variant="error" message={regError} onClose={() => setRegError("")} />}

          <section className="space-y-5 rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
            <div>
              <h3 className="text-base font-semibold text-slate-900">RAG Regression Testing</h3>
              <p className="mt-1 text-xs text-slate-500">
                Genera un dataset di domande con fonti attese, esegui benchmark con configurazioni
                diverse e confronta le metriche. I giudici LLM e il fallback lessicale sono
                indicativi: il dataset va curato per usi rigorosi.
              </p>
            </div>

            <div className="grid gap-4 lg:grid-cols-3">
              <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50/70 p-4">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  1 · Dataset
                </p>
                <label className="block text-xs font-medium text-slate-600">
                  Gruppo
                  <input
                    value={group}
                    onChange={(event) => setGroup(event.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                  />
                </label>
                <label className="block text-xs font-medium text-slate-600">
                  Documento sorgente
                  <select
                    value={genDoc}
                    onChange={(event) => setGenDoc(event.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                  >
                    <option value="">Seleziona…</option>
                    {documents.map((document) => (
                      <option key={document.id} value={document.id}>
                        {document.filename}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="block text-xs font-medium text-slate-600">
                  Casi da generare
                  <input
                    type="number"
                    min={1}
                    max={100}
                    value={genCount}
                    onChange={(event) => setGenCount(Number(event.target.value))}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                  />
                </label>
                <button
                  type="button"
                  onClick={() => void handleGenerate()}
                  disabled={busy}
                  className="btn-primary w-full"
                >
                  Genera dataset sintetico
                </button>
                <p className="text-[11px] text-slate-500">
                  {cases.length} casi nel gruppo «{group}» ·{" "}
                  {cases.filter((item) => item.is_unanswerable).length} senza risposta attesa
                </p>
              </div>

              <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50/70 p-4">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  2 · Caso manuale
                </p>
                <textarea
                  value={newQuestion}
                  onChange={(event) => setNewQuestion(event.target.value)}
                  placeholder="Domanda di test"
                  rows={2}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                />
                <textarea
                  value={newAnswer}
                  onChange={(event) => setNewAnswer(event.target.value)}
                  placeholder="Risposta attesa (facoltativa)"
                  rows={2}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                />
                <label className="flex items-center gap-2 text-xs text-slate-600">
                  <input
                    type="checkbox"
                    checked={newUnanswerable}
                    onChange={(event) => setNewUnanswerable(event.target.checked)}
                  />
                  Domanda senza risposta nel documento
                </label>
                <button
                  type="button"
                  onClick={() => void handleAddCase()}
                  disabled={busy}
                  className="btn-ghost w-full"
                >
                  Aggiungi caso
                </button>
              </div>

              <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50/70 p-4">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  3 · Benchmark
                </p>
                <label className="block text-xs font-medium text-slate-600">
                  Etichetta configurazione
                  <input
                    value={runLabel}
                    onChange={(event) => setRunLabel(event.target.value)}
                    placeholder="RAG v1, RAG v2…"
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                  />
                </label>
                <label className="block text-xs font-medium text-slate-600">
                  Modalità
                  <select
                    value={runMode}
                    onChange={(event) => setRunMode(event.target.value as typeof runMode)}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                  >
                    <option value="vector">Vettoriale</option>
                    <option value="hybrid">Ibrida</option>
                    <option value="rerank">Ibrida + rerank</option>
                  </select>
                </label>
                <label className="block text-xs font-medium text-slate-600">
                  Top K
                  <input
                    type="number"
                    min={1}
                    max={20}
                    value={runTopK}
                    onChange={(event) => setRunTopK(Number(event.target.value))}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                  />
                </label>
                <button
                  type="button"
                  onClick={() => void handleRun()}
                  disabled={busy || cases.length === 0}
                  className="btn-primary w-full"
                >
                  Avvia benchmark
                </button>
              </div>
            </div>

            {job && (
              <div className="rounded-lg bg-slate-50 px-4 py-2 text-xs text-slate-600">
                Job {job.id.slice(0, 8)} · {job.status} · {job.progress}% — {job.message}
              </div>
            )}
            {busy && <Spinner label="Elaborazione in corso…" />}

            <div className="overflow-x-auto">
              <table className="w-full min-w-[900px] text-left text-xs">
                <thead className="bg-slate-50 text-[10px] uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-3 py-2 font-semibold">×</th>
                    <th className="px-3 py-2 font-semibold">Benchmark</th>
                    <th className="px-3 py-2 font-semibold">Stato</th>
                    <th className="px-3 py-2 font-semibold">Casi</th>
                    {METRIC_COLUMNS.map((column) => (
                      <th key={column.key} className="px-3 py-2 font-semibold">
                        {column.label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {runs.map((run) => (
                    <tr key={run.id} className="hover:bg-slate-50/70">
                      <td className="px-3 py-2">
                        <input
                          type="checkbox"
                          checked={selected.includes(run.id)}
                          onChange={() => toggleRun(run.id)}
                          disabled={run.status !== "completed"}
                        />
                      </td>
                      <td className="px-3 py-2">
                        <p className="font-semibold text-slate-800">{run.label}</p>
                        <p className="text-[10px] text-slate-400">{formatDate(run.created_at)}</p>
                      </td>
                      <td className="px-3 py-2">
                        <span
                          className={`rounded px-2 py-0.5 font-semibold ${
                            run.status === "completed"
                              ? "bg-emerald-50 text-emerald-700"
                              : run.status === "failed"
                                ? "bg-red-50 text-red-700"
                                : "bg-amber-50 text-amber-700"
                          }`}
                        >
                          {run.status}
                        </span>
                      </td>
                      <td className="px-3 py-2 text-slate-600">{run.case_count}</td>
                      {METRIC_COLUMNS.map((column) => (
                        <td key={column.key} className="px-3 py-2 text-slate-700">
                          {run.metrics && typeof run.metrics[column.key] === "number"
                            ? scorePercent(run.metrics[column.key])
                            : "—"}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
              {runs.length === 0 && (
                <p className="py-6 text-center text-sm text-slate-500">
                  Nessun benchmark eseguito. Genera un dataset e avvia la prima configurazione.
                </p>
              )}
            </div>

            <div className="flex items-center justify-between gap-3">
              <p className="text-[11px] text-slate-500">
                Seleziona due benchmark completati per confrontare le metriche.
              </p>
              <button
                type="button"
                onClick={() => void handleCompare()}
                disabled={selected.length !== 2 || busy}
                className="btn-ghost"
              >
                Confronta configurazioni
              </button>
            </div>

            {comparison && (
              <div className="overflow-x-auto rounded-xl border border-slate-200">
                <table className="w-full min-w-[520px] text-left text-xs">
                  <thead className="bg-slate-50 text-[10px] uppercase tracking-wide text-slate-500">
                    <tr>
                      <th className="px-4 py-2 font-semibold">Metrica</th>
                      <th className="px-4 py-2 font-semibold">{comparison.baseline.label}</th>
                      <th className="px-4 py-2 font-semibold">{comparison.candidate.label}</th>
                      <th className="px-4 py-2 font-semibold">Delta</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {Object.entries(comparison.metric_labels).map(([key, label]) => {
                      const delta = comparison.deltas[key] ?? 0;
                      return (
                        <tr key={key}>
                          <td className="px-4 py-2 font-medium text-slate-700">{label}</td>
                          <td className="px-4 py-2 text-slate-600">
                            {scorePercent(comparison.baseline.metrics[key] ?? 0)}
                          </td>
                          <td className="px-4 py-2 text-slate-600">
                            {scorePercent(comparison.candidate.metrics[key] ?? 0)}
                          </td>
                          <td
                            className={`px-4 py-2 font-semibold ${
                              delta > 0
                                ? "text-emerald-600"
                                : delta < 0
                                  ? "text-red-600"
                                  : "text-slate-500"
                            }`}
                          >
                            {delta > 0 ? "+" : ""}
                            {scorePercent(delta)}
                          </td>
                        </tr>
                      );
                    })}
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
