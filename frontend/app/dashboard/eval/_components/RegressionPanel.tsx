"use client";

import Alert from "@/components/Alert";
import Spinner from "@/components/Spinner";
import ComparisonTable from "./ComparisonTable";
import RunsTable from "./RunsTable";
import type { EvalState } from "../_hooks/useEval";

type Props = {
  evalState: EvalState;
};

export default function RegressionPanel({ evalState }: Props) {
  const {
    cases,
    runs,
    documents,
    group,
    setGroup,
    genDoc,
    setGenDoc,
    genCount,
    setGenCount,
    newQuestion,
    setNewQuestion,
    newAnswer,
    setNewAnswer,
    newUnanswerable,
    setNewUnanswerable,
    runLabel,
    setRunLabel,
    runMode,
    setRunMode,
    runTopK,
    setRunTopK,
    selected,
    comparison,
    job,
    regError,
    setRegError,
    busy,
    handleGenerate,
    handleAddCase,
    handleRun,
    handleCompare,
    toggleRun,
  } = evalState;

  return (
    <>
      {regError && (
        <Alert variant="error" message={regError} onClose={() => setRegError("")} />
      )}

      <section className="space-y-5 rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
        <div>
          <h3 className="text-base font-semibold text-slate-900">RAG Regression Testing</h3>
          <p className="mt-1 text-xs text-slate-500">
            Genera un dataset di domande con fonti attese, esegui benchmark con
            configurazioni diverse e confronta le metriche. I giudici LLM e il fallback
            lessicale sono indicativi: il dataset va curato per usi rigorosi.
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

        <RunsTable runs={runs} selected={selected} onToggle={toggleRun} />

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

        {comparison && <ComparisonTable comparison={comparison} />}
      </section>
    </>
  );
}
