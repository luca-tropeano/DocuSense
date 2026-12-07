"use client";

import Alert from "@/components/Alert";
import Spinner from "@/components/Spinner";
import EvalEvents from "./_components/EvalEvents";
import EvalSummary from "./_components/EvalSummary";
import RegressionPanel from "./_components/RegressionPanel";
import { useEval } from "./_hooks/useEval";

export default function EvalPage() {
  const evalState = useEval();

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold tracking-tight text-slate-900">
            Qualità RAG
          </h2>
          <p className="mt-1 text-sm text-slate-500">
            Metriche sulle risposte generate e regression testing della pipeline di
            retrieval.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void evalState.load()}
          className="btn-ghost"
          disabled={evalState.loading}
        >
          Aggiorna
        </button>
      </div>

      {evalState.error && (
        <Alert
          variant="error"
          message={evalState.error}
          onClose={() => evalState.setError("")}
        />
      )}

      {evalState.loading ? (
        <div className="flex items-center justify-center rounded-2xl border border-slate-200 bg-white py-16">
          <Spinner label="Caricamento metriche…" />
        </div>
      ) : (
        <>
          {evalState.metrics && (
            <EvalSummary metrics={evalState.metrics} maxDay={evalState.maxDay} />
          )}

          <EvalEvents events={evalState.events} />

          <RegressionPanel evalState={evalState} />
        </>
      )}
    </div>
  );
}
