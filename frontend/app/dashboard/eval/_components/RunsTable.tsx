"use client";

import { formatDate, scorePercent } from "@/lib/format";
import type { EvalRun } from "@/lib/types";
import { METRIC_COLUMNS } from "./metricColumns";

type Props = {
  runs: EvalRun[];
  selected: string[];
  onToggle: (id: string) => void;
};

export default function RunsTable({ runs, selected, onToggle }: Props) {
  return (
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
                  onChange={() => onToggle(run.id)}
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
  );
}
