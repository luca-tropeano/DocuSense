"use client";

import { scorePercent } from "@/lib/format";
import type { EvalCompare } from "@/lib/types";

type Props = {
  comparison: EvalCompare;
};

export default function ComparisonTable({ comparison }: Props) {
  return (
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
  );
}
