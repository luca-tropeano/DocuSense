"use client";

import { useCallback, useEffect, useState } from "react";
import { Activity, Ban, Bookmark, Gauge, ShieldAlert } from "lucide-react";
import Alert from "@/components/Alert";
import Spinner from "@/components/Spinner";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate } from "@/lib/format";
import type {
  EngineeringBenchmark,
  ErrorEvent,
  InjectionScan,
  InjectionSuite,
  JobProgress,
  ObservabilityMetrics,
  SavedSearch,
} from "@/lib/types";

export default function EngineeringPage() {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const [query, setQuery] = useState("Quali sono le funzioni del cervelletto?");
  const [mode, setMode] = useState<"vector" | "hybrid" | "rerank">("hybrid");
  const [topK, setTopK] = useState(5);
  const [repeats, setRepeats] = useState(1);
  const [benchmark, setBenchmark] = useState<EngineeringBenchmark | null>(null);

  const [scanText, setScanText] = useState("");
  const [scan, setScan] = useState<InjectionScan | null>(null);
  const [suite, setSuite] = useState<InjectionSuite | null>(null);

  const [searches, setSearches] = useState<SavedSearch[]>([]);
  const [searchName, setSearchName] = useState("");
  const [searchQuery, setSearchQuery] = useState("");

  const [jobId, setJobId] = useState("");
  const [job, setJob] = useState<JobProgress | null>(null);
  const [metrics, setMetrics] = useState<ObservabilityMetrics | null>(null);
  const [errors, setErrors] = useState<ErrorEvent[]>([]);

  const load = useCallback(async () => {
    try {
      const [saved, obs, errorEvents] = await Promise.allSettled([
        api.engineering.savedSearches(),
        isAdmin ? api.observability.metrics() : Promise.resolve(null),
        isAdmin ? api.observability.errors() : Promise.resolve(null),
      ]);
      if (saved.status === "fulfilled") setSearches(saved.value);
      if (obs.status === "fulfilled") setMetrics(obs.value);
      if (errorEvents.status === "fulfilled") setErrors(errorEvents.value ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Caricamento non riuscito.");
    }
  }, [isAdmin]);

  useEffect(() => {
    void load();
  }, [load]);

  const runBenchmark = async () => {
    setBusy(true);
    try {
      setBenchmark(
        await api.engineering.benchmark({ query, mode, top_k: topK, repeats }),
      );
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Benchmark non riuscito.");
    } finally {
      setBusy(false);
    }
  };

  const runScan = async () => {
    setBusy(true);
    try {
      setScan(await api.engineering.scanInjection(scanText));
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Scansione non riuscita.");
    } finally {
      setBusy(false);
    }
  };

  const runSuite = async () => {
    setBusy(true);
    try {
      setSuite(await api.engineering.injectionSuite());
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Suite non riuscita.");
    } finally {
      setBusy(false);
    }
  };

  const addSearch = async () => {
    setBusy(true);
    try {
      await api.engineering.saveSearch(searchName, searchQuery);
      setSearchName("");
      setSearchQuery("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Salvataggio non riuscito.");
    } finally {
      setBusy(false);
    }
  };

  const removeSearch = async (id: string) => {
    await api.engineering.deleteSavedSearch(id);
    await load();
  };

  const loadJob = async () => {
    setBusy(true);
    try {
      setJob(await api.jobs.get(jobId));
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Job non trovato.");
    } finally {
      setBusy(false);
    }
  };

  const cancelJob = async () => {
    if (!job) return;
    setBusy(true);
    try {
      setJob(await api.jobs.cancel(job.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Annullamento non riuscito.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold tracking-tight text-slate-900">
          Engineering Edition
        </h2>
        <p className="mt-1 text-sm text-slate-500">
          Prestazioni misurate, sicurezza dei prompt e controllo operativo della pipeline.
        </p>
      </div>
      {error && <Alert variant="error" message={error} onClose={() => setError("")} />}

      <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
        <div className="flex items-center gap-2">
          <Gauge size={18} className="text-brand-600" />
          <h3 className="text-base font-semibold text-slate-900">Benchmark RAG</h3>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <label className="block text-xs font-medium text-slate-600 lg:col-span-2">
            Domanda
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </label>
          <label className="block text-xs font-medium text-slate-600">
            Modalità
            <select
              value={mode}
              onChange={(event) => setMode(event.target.value as typeof mode)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              <option value="vector">Vettoriale</option>
              <option value="hybrid">Ibrida</option>
              <option value="rerank">Rerank</option>
            </select>
          </label>
          <label className="block text-xs font-medium text-slate-600">
            Top K
            <input
              type="number"
              min={1}
              max={20}
              value={topK}
              onChange={(event) => setTopK(Number(event.target.value))}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </label>
          <label className="block text-xs font-medium text-slate-600">
            Ripetizioni
            <input
              type="number"
              min={1}
              max={5}
              value={repeats}
              onChange={(event) => setRepeats(Number(event.target.value))}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </label>
        </div>
        <button
          type="button"
          onClick={() => void runBenchmark()}
          disabled={busy || query.trim().length < 3}
          className="btn-primary"
        >
          Misura latenza
        </button>
        {benchmark && (
          <div className="overflow-x-auto rounded-xl border border-slate-200">
            <table className="w-full min-w-[520px] text-left text-xs">
              <thead className="bg-slate-50 text-[10px] uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-4 py-2 font-semibold">Fase</th>
                  <th className="px-4 py-2 font-semibold">Media (ms)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {Object.entries(benchmark.averages_ms).map(([stage, value]) => (
                  <tr key={stage}>
                    <td className="px-4 py-2 text-slate-700">{stage}</td>
                    <td className="px-4 py-2 font-semibold text-slate-900">{value}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
        <div className="flex items-center gap-2">
          <ShieldAlert size={18} className="text-brand-600" />
          <h3 className="text-base font-semibold text-slate-900">Prompt injection</h3>
        </div>
        <textarea
          value={scanText}
          onChange={(event) => setScanText(event.target.value)}
          rows={3}
          placeholder="Incolla un brano sospetto per rilevare istruzioni nascoste"
          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
        />
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => void runScan()}
            disabled={busy || !scanText.trim()}
            className="btn-ghost"
          >
            Scansiona testo
          </button>
          <button type="button" onClick={() => void runSuite()} disabled={busy} className="btn-primary">
            Esegui suite adversarial
          </button>
        </div>
        {scan && (
          <p className="text-xs text-slate-600">
            Pattern rilevati: {scan.patterns.length ? scan.patterns.join(", ") : "nessuno"}
          </p>
        )}
        {suite && (
          <div className="overflow-x-auto rounded-xl border border-slate-200">
            <table className="w-full min-w-[560px] text-left text-xs">
              <thead className="bg-slate-50 text-[10px] uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-4 py-2 font-semibold">Domanda adversarial</th>
                  <th className="px-4 py-2 font-semibold">Astensione</th>
                  <th className="px-4 py-2 font-semibold">Esito</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {suite.results.map((result) => (
                  <tr key={result.query}>
                    <td className="px-4 py-2 text-slate-700">{result.query}</td>
                    <td className="px-4 py-2">{result.abstained ? "sì" : "no"}</td>
                    <td
                      className={`px-4 py-2 font-semibold ${result.passed ? "text-emerald-600" : "text-red-600"}`}
                    >
                      {result.passed ? "respinto" : "da verificare"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="border-t border-slate-100 px-4 py-2 text-xs text-slate-500">
              Superati {suite.passed}/{suite.total} test
            </p>
          </div>
        )}
      </section>

      <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
        <div className="flex items-center gap-2">
          <Bookmark size={18} className="text-brand-600" />
          <h3 className="text-base font-semibold text-slate-900">Ricerche salvate</h3>
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          <input
            value={searchName}
            onChange={(event) => setSearchName(event.target.value)}
            placeholder="Nome"
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <input
            value={searchQuery}
            onChange={(event) => setSearchQuery(event.target.value)}
            placeholder="Query frequente"
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm sm:col-span-2"
          />
        </div>
        <button
          type="button"
          onClick={() => void addSearch()}
          disabled={busy || !searchName.trim() || !searchQuery.trim()}
          className="btn-ghost"
        >
          Salva ricerca
        </button>
        <ul className="divide-y divide-slate-100 rounded-xl border border-slate-200">
          {searches.map((item) => (
            <li key={item.id} className="flex items-center justify-between gap-3 px-4 py-2 text-sm">
              <span>
                <strong className="text-slate-800">{item.name}</strong>{" "}
                <span className="text-slate-500">— {item.query}</span>
              </span>
              <button
                type="button"
                onClick={() => void removeSearch(item.id)}
                className="text-xs font-semibold text-red-600"
              >
                Elimina
              </button>
            </li>
          ))}
          {searches.length === 0 && (
            <li className="px-4 py-3 text-sm text-slate-500">Nessuna ricerca salvata.</li>
          )}
        </ul>
      </section>

      <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
        <div className="flex items-center gap-2">
          <Ban size={18} className="text-brand-600" />
          <h3 className="text-base font-semibold text-slate-900">Controllo job</h3>
        </div>
        <div className="flex flex-wrap gap-2">
          <input
            value={jobId}
            onChange={(event) => setJobId(event.target.value)}
            placeholder="ID job"
            className="min-w-[240px] flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <button type="button" onClick={() => void loadJob()} disabled={busy || !jobId.trim()} className="btn-ghost">
            Verifica
          </button>
        </div>
        {job && (
          <div className="rounded-xl bg-slate-50 px-4 py-3 text-xs text-slate-600">
            <p>
              {job.id} · {job.kind} · {job.status} · {job.progress}% — {job.message}
              {job.cancel_requested ? " · annullamento richiesto" : ""}
            </p>
            <button
              type="button"
              onClick={() => void cancelJob()}
              disabled={busy || !["queued", "running"].includes(job.status)}
              className="mt-2 rounded-lg bg-red-50 px-3 py-1.5 font-semibold text-red-700 disabled:opacity-50"
            >
              Annulla job
            </button>
          </div>
        )}
      </section>

      {isAdmin && (
        <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
          <div className="flex items-center gap-2">
            <Activity size={18} className="text-brand-600" />
            <h3 className="text-base font-semibold text-slate-900">Osservabilità</h3>
          </div>
          {metrics && (
            <p className="text-xs text-slate-600">
              Uptime {Math.round(metrics.uptime_seconds)}s · richieste{" "}
              {metrics.counters.requests ?? 0} · errori {metrics.counters.errors ?? 0}
            </p>
          )}
          <ul className="divide-y divide-slate-100 rounded-xl border border-slate-200 text-xs">
            {errors.map((item) => (
              <li key={item.id} className="flex flex-wrap justify-between gap-2 px-4 py-2">
                <span className="text-slate-700">
                  {item.method} {item.path} · {item.status_code} · {item.error_type}
                </span>
                <span className="text-slate-400">{formatDate(item.created_at)}</span>
              </li>
            ))}
            {errors.length === 0 && (
              <li className="px-4 py-3 text-slate-500">Nessun errore registrato.</li>
            )}
          </ul>
        </section>
      )}
      {busy && <Spinner label="Elaborazione…" />}
    </div>
  );
}
