"use client";

import { RotateCcw } from "lucide-react";
import StatusBadge from "@/components/StatusBadge";
import { formatBytes, formatDate } from "@/lib/format";
import type { Document } from "@/lib/types";

type Props = {
  document: Document;
  versions: Document[];
  busyId: string | null;
  onClose: () => void;
  onRestore: (version: Document) => void;
};

export default function VersionsPanel({
  document,
  versions,
  busyId,
  onClose,
  onRestore,
}: Props) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
      <div className="mb-4 flex items-center justify-between gap-3">
        <div>
          <h3 className="text-base font-semibold text-slate-900">
            Versioni di {document.filename}
          </h3>
          <p className="mt-0.5 text-xs text-slate-500">
            {versions.length} versioni disponibili
          </p>
        </div>
        <button type="button" onClick={onClose} className="btn-ghost">
          Chiudi
        </button>
      </div>
      <div className="space-y-2">
        {versions.map((version) => (
          <div
            key={version.id}
            className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 px-4 py-3"
          >
            <span className="font-semibold text-slate-800">v{version.version}</span>
            <StatusBadge status={version.status} />
            <span className="text-xs text-slate-500">
              {formatDate(version.created_at)} · {formatBytes(version.size_bytes)}
            </span>
            {!version.is_current && (
              <button
                type="button"
                onClick={() => onRestore(version)}
                disabled={busyId === version.id}
                className="ml-auto inline-flex items-center gap-1.5 rounded-lg bg-brand-50 px-2.5 py-1 text-xs font-semibold text-brand-700 hover:bg-brand-100 disabled:opacity-50"
              >
                <RotateCcw size={13} />
                Ripristina
              </button>
            )}
            {version.is_current && (
              <span className="ml-auto text-xs font-semibold text-emerald-600">Attuale</span>
            )}
          </div>
        ))}
      </div>
    </section>
  );
}
