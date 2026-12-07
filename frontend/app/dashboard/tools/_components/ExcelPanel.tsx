"use client";

import { Play } from "lucide-react";
import Spinner from "@/components/Spinner";
import SourceList from "./SourceList";
import type { ToolsState } from "../_hooks/useTools";

type Props = {
  tools: ToolsState;
};

export default function ExcelPanel({ tools }: Props) {
  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
        <h3 className="mb-3 text-base font-semibold text-slate-900">Analisi Excel</h3>
        <label className="block text-sm">
          <span className="mb-1 block font-medium text-slate-700">Foglio di calcolo</span>
          <select
            value={tools.excelId}
            onChange={(event) => tools.setExcelId(event.target.value)}
            className="input-field"
          >
            <option value="">Seleziona un file</option>
            {tools.documents
              .filter((doc) => doc.file_type === "xlsx" && doc.status === "ready")
              .map((doc) => (
                <option key={doc.id} value={doc.id}>
                  {doc.filename}
                </option>
              ))}
          </select>
        </label>
        <textarea
          value={tools.excelQuestion}
          onChange={(event) => tools.setExcelQuestion(event.target.value)}
          rows={3}
          className="input-field mt-4"
        />
        <button
          type="button"
          onClick={() => void tools.runExcel()}
          disabled={tools.busy === "excel"}
          className="btn-primary mt-4 w-full"
        >
          {tools.busy === "excel" ? (
            <Spinner size={18} label="Analisi…" />
          ) : (
            <>
              <Play size={16} /> Analizza
            </>
          )}
        </button>
      </section>
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card lg:col-span-2">
        {!tools.excel ? (
          <p className="text-sm text-slate-500">
            Domande utili: media, somma, massimo, minimo, conteggio di una colonna.
          </p>
        ) : (
          <>
            <p className="rounded-xl bg-brand-50 px-4 py-3 text-sm font-medium text-brand-900">
              {tools.excel.answer}
            </p>
            <pre className="mt-4 overflow-auto rounded-xl bg-slate-50 p-3 text-xs text-slate-600">
              {JSON.stringify(tools.excel.details, null, 2)}
            </pre>
            <SourceList sources={tools.excel.sources} />
          </>
        )}
      </section>
    </div>
  );
}
