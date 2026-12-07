"use client";

import { Play } from "lucide-react";
import Spinner from "@/components/Spinner";
import DocumentPicker from "./DocumentPicker";
import SourceList from "./SourceList";
import type { ToolsState } from "../_hooks/useTools";

type Props = {
  tools: ToolsState;
};

export default function ComparePanel({ tools }: Props) {
  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
        <h3 className="mb-3 text-base font-semibold text-slate-900">
          Appunti da confrontare
        </h3>
        <DocumentPicker
          documents={tools.documents}
          selected={tools.compareIds}
          onChange={tools.setCompareIds}
          max={4}
        />
        <input
          value={tools.question}
          onChange={(event) => tools.setQuestion(event.target.value)}
          placeholder="Aspetto da confrontare (facoltativo)"
          className="input-field mt-4"
        />
        <button
          type="button"
          onClick={() => void tools.runCompare()}
          disabled={tools.busy === "compare"}
          className="btn-primary mt-4 w-full"
        >
          {tools.busy === "compare" ? (
            <Spinner size={18} label="Confronto…" />
          ) : (
            <>
              <Play size={16} /> Confronta
            </>
          )}
        </button>
      </section>
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card lg:col-span-2">
        {!tools.compare ? (
          <p className="text-sm text-slate-500">
            Seleziona gli appunti e avvia il confronto.
          </p>
        ) : (
          <>
            <p className="text-sm leading-relaxed text-slate-700">{tools.compare.summary}</p>
            <div className="mt-4 overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500">
                  <tr>
                    <th className="px-3 py-2">Aspetto</th>
                    {tools.compareIds.map((id) => (
                      <th key={id} className="px-3 py-2">
                        {tools.filenameById.get(id) ?? id.slice(0, 8)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {tools.compare.rows.map((row, index) => (
                    <tr key={`${row.aspect}-${index}`}>
                      <td className="px-3 py-2 font-medium text-slate-800">{row.aspect}</td>
                      {tools.compareIds.map((id) => (
                        <td key={id} className="px-3 py-2 text-slate-600">
                          {row.values[id] ??
                            row.values[tools.filenameById.get(id) ?? ""] ??
                            "—"}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <SourceList sources={tools.compare.sources} />
          </>
        )}
      </section>
    </div>
  );
}
