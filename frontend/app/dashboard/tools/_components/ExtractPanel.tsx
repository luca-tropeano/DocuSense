"use client";

import { Download, Play } from "lucide-react";
import Spinner from "@/components/Spinner";
import { downloadFile, toExcelHtml } from "../_lib/export";
import DocumentPicker from "./DocumentPicker";
import SourceList from "./SourceList";
import type { ToolsState } from "../_hooks/useTools";

type Props = {
  tools: ToolsState;
};

export default function ExtractPanel({ tools }: Props) {
  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
        <h3 className="mb-3 text-base font-semibold text-slate-900">
          Estrazione strutturata
        </h3>
        <DocumentPicker
          documents={tools.documents}
          selected={tools.extractIds}
          onChange={tools.setExtractIds}
        />
        <textarea
          value={tools.schemaHint}
          onChange={(event) => tools.setSchemaHint(event.target.value)}
          rows={4}
          className="input-field mt-4"
          placeholder="Cosa vuoi estrarre?"
        />
        <button
          type="button"
          onClick={() => void tools.runExtract()}
          disabled={tools.busy === "extract"}
          className="btn-primary mt-4 w-full"
        >
          {tools.busy === "extract" ? (
            <Spinner size={18} label="Estrazione…" />
          ) : (
            <>
              <Play size={16} /> Estrai
            </>
          )}
        </button>
      </section>
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card lg:col-span-2">
        {!tools.extract ? (
          <p className="text-sm text-slate-500">
            Configura l&apos;estrazione e avvia l&apos;analisi.
          </p>
        ) : (
          <>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() =>
                  downloadFile(
                    tools.extract!.csv,
                    "docusense-estrazione.csv",
                    "text/csv;charset=utf-8",
                  )
                }
                className="btn-ghost"
              >
                <Download size={16} /> Esporta CSV
              </button>
              <button
                type="button"
                onClick={() =>
                  downloadFile(
                    toExcelHtml(tools.extract!.data),
                    "docusense-estrazione.xls",
                    "application/vnd.ms-excel",
                  )
                }
                className="btn-ghost"
              >
                <Download size={16} /> Esporta Excel
              </button>
            </div>
            <pre className="mt-4 max-h-96 overflow-auto rounded-xl bg-slate-900 p-4 text-xs leading-relaxed text-slate-100">
              {JSON.stringify(tools.extract.data, null, 2)}
            </pre>
            <SourceList sources={tools.extract.sources} />
          </>
        )}
      </section>
    </div>
  );
}
