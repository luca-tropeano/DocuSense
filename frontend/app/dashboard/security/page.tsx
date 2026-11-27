"use client";

import { useCallback, useEffect, useState } from "react";
import { ShieldAlert, ShieldCheck } from "lucide-react";
import Alert from "@/components/Alert";
import Spinner from "@/components/Spinner";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/format";
import type { SecurityFinding } from "@/lib/types";

type Filter = "all" | "high" | "medium" | "low";

const severityLabels: Record<SecurityFinding["severity"], string> = {
  high: "Alta",
  medium: "Media",
  low: "Bassa",
};

export default function SecurityPage() {
  const [findings, setFindings] = useState<SecurityFinding[]>([]);
  const [filter, setFilter] = useState<Filter>("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setFindings(await api.security.findings());
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Rilevamenti non disponibili.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const shown = findings.filter(
    (item) => filter === "all" || item.severity === filter,
  );
  const highCount = findings.filter((item) => item.severity === "high").length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold tracking-tight text-slate-900">
            Sicurezza documenti
          </h2>
          <p className="mt-1 text-sm text-slate-500">
            Ogni documento viene analizzato prima dell&apos;indicizzazione. I
            valori sensibili mostrati sono sempre mascherati.
          </p>
        </div>
        <button type="button" onClick={() => void load()} className="btn-ghost" disabled={loading}>
          Aggiorna
        </button>
      </div>

      {highCount > 0 && (
        <Alert
          variant="error"
          message={`${highCount} ${highCount === 1 ? "rilevamento critico richiede" : "rilevamenti critici richiedono"} una revisione. Apri i documenti nella panoramica e conferma la verifica per indicizzarli.`}
        />
      )}
      {error && <Alert variant="error" message={error} onClose={() => setError("")} />}

      <div className="grid gap-4 sm:grid-cols-3">
        {(["high", "medium", "low"] as const).map((severity) => (
          <div key={severity} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-card">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Rischio {severityLabels[severity]}
            </p>
            <p className="mt-2 text-2xl font-semibold text-slate-900">
              {findings.filter((item) => item.severity === severity).length}
            </p>
          </div>
        ))}
      </div>

      <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-card">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-4 sm:px-6">
          <h3 className="text-base font-semibold text-slate-900">Rilevamenti</h3>
          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-1">
            {(["all", "high", "medium", "low"] as const).map((value) => (
              <button
                key={value}
                type="button"
                onClick={() => setFilter(value)}
                className={`rounded-md px-2.5 py-1.5 text-xs font-semibold transition ${
                  filter === value ? "bg-white text-brand-700 shadow-sm" : "text-slate-500"
                }`}
              >
                {value === "all" ? "Tutti" : severityLabels[value]}
              </button>
            ))}
          </div>
        </div>

        {loading ? (
          <div className="flex justify-center py-14">
            <Spinner label="Caricamento rilevamenti…" />
          </div>
        ) : shown.length === 0 ? (
          <div className="flex flex-col items-center px-6 py-16 text-center">
            <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-emerald-50 text-emerald-600">
              <ShieldCheck size={26} />
            </span>
            <h4 className="mt-4 text-base font-semibold text-slate-800">
              Nessun rilevamento
            </h4>
            <p className="mt-1 max-w-sm text-sm text-slate-500">
              Non sono state trovate informazioni sensibili nei documenti disponibili.
            </p>
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {shown.map((finding) => (
              <div key={finding.id} className="flex flex-wrap items-start gap-3 px-5 py-4 sm:px-6">
                <span
                  className={`rounded-md px-2 py-1 text-[11px] font-bold uppercase ${
                    finding.severity === "high"
                      ? "bg-red-50 text-red-700"
                      : finding.severity === "medium"
                        ? "bg-amber-50 text-amber-700"
                        : "bg-slate-100 text-slate-600"
                  }`}
                >
                  {severityLabels[finding.severity]}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="flex items-center gap-1.5 text-sm font-medium text-slate-800">
                    <ShieldAlert size={14} className="shrink-0 text-slate-400" />
                    {finding.document_filename || "Documento"} · {finding.location}
                  </p>
                  <p className="mt-1 text-xs text-slate-600">{finding.snippet}</p>
                  <p className="mt-1 text-[11px] text-slate-400">
                    Rilevato il {formatDate(finding.created_at)}
                  </p>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
