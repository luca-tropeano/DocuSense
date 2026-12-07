"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import type {
  Document,
  EvalCase,
  EvalCompare,
  EvalEvent,
  EvalMetrics,
  EvalRun,
  JobProgress,
} from "@/lib/types";

export function useEval() {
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

  return {
    metrics,
    events,
    loading,
    error,
    setError,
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
    maxDay,
    load,
    loadRegression,
    handleGenerate,
    handleAddCase,
    handleRun,
    handleCompare,
    toggleRun,
  };
}

export type EvalState = ReturnType<typeof useEval>;
