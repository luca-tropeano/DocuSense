"use client";

import type { ToolsState } from "../_hooks/useTools";

type Props = {
  tools: ToolsState;
};

export default function SecurityPanel({ tools }: Props) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
      <h3 className="mb-4 text-base font-semibold text-slate-900">
        Document Security Scan
      </h3>
      {tools.findings.length === 0 ? (
        <p className="text-sm text-slate-500">
          Nessun rilevamento di sicurezza negli appunti disponibili.
        </p>
      ) : (
        <div className="space-y-2">
          {tools.findings.map((finding) => (
            <div
              key={finding.id}
              className="flex flex-wrap items-start gap-3 rounded-xl border border-slate-200 px-4 py-3"
            >
              <span
                className={`rounded-md px-2 py-1 text-[11px] font-bold uppercase ${
                  finding.severity === "high"
                    ? "bg-red-50 text-red-700"
                    : finding.severity === "medium"
                      ? "bg-amber-50 text-amber-700"
                      : "bg-slate-100 text-slate-600"
                }`}
              >
                {finding.severity}
              </span>
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium text-slate-800">
                  {finding.document_filename || "Appunto"} · {finding.location}
                </p>
                <p className="mt-0.5 text-xs text-slate-500">{finding.snippet}</p>
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
