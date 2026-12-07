"use client";

import {
  CheckCircle2,
  Eye,
  FileSpreadsheet,
  FileText,
  FolderOpen,
  History,
  Pencil,
  ShieldAlert,
  Trash2,
  UploadCloud,
  Users,
} from "lucide-react";
import Alert from "@/components/Alert";
import Spinner from "@/components/Spinner";
import StatusBadge from "@/components/StatusBadge";
import { formatBytes, typeLabel } from "@/lib/format";
import type { Document } from "@/lib/types";

function FileTypeIcon({ type }: { type: Document["file_type"] }) {
  if (type === "xlsx")
    return <FileSpreadsheet size={18} className="text-emerald-600" />;
  if (type === "docx")
    return <FileText size={18} className="text-sky-600" />;
  if (type === "txt")
    return <FileText size={18} className="text-slate-500" />;
  return <FileText size={18} className="text-red-500" />;
}

type Props = {
  documents: Document[];
  loading: boolean;
  loadError: string;
  needsPolling: boolean;
  busyId: string | null;
  onAcknowledge: (doc: Document) => void;
  onPreview: (doc: Document) => void;
  onRename: (doc: Document) => void;
  onVersions: (doc: Document) => void;
  onAcl: (doc: Document) => void;
  onDelete: (doc: Document) => void;
  onUploadClick: () => void;
};

export default function DocumentsTable({
  documents,
  loading,
  loadError,
  needsPolling,
  busyId,
  onAcknowledge,
  onPreview,
  onRename,
  onVersions,
  onAcl,
  onDelete,
  onUploadClick,
}: Props) {
  return (
    <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-card">
      <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4 sm:px-6">
        <div>
          <h3 className="text-base font-semibold text-slate-900">I tuoi appunti</h3>
          <p className="mt-0.5 text-xs text-slate-500">
            {documents.length}{" "}
            {documents.length === 1 ? "appunto presente" : "appunti presenti"}
            {needsPolling && " · aggiornamento automatico attivo"}
          </p>
        </div>
      </div>

      {loadError && <Alert variant="error" message={loadError} className="m-5" />}

      {loading ? (
        <div className="flex items-center justify-center py-16">
          <Spinner label="Caricamento appunti…" />
        </div>
      ) : documents.length === 0 && !loadError ? (
        <div className="flex flex-col items-center px-6 py-16 text-center">
          <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-slate-100 text-slate-400">
            <FolderOpen size={26} />
          </span>
          <h4 className="mt-4 text-base font-semibold text-slate-800">
            Nessun appunto caricato
          </h4>
          <p className="mt-1 max-w-sm text-sm text-slate-500">
            Carica una dispensa, un libro o i tuoi appunti per iniziare a fare domande e ripassare.
          </p>
          <button type="button" onClick={onUploadClick} className="btn-primary mt-5">
            <UploadCloud size={16} />
            Carica il primo appunto
          </button>
          <p className="mt-4 text-xs text-slate-400">
            1. Carica il file · 2. Attendi la preparazione · 3. Fai una domanda in Chat
          </p>
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-5 py-3 sm:px-6">Appunto</th>
                <th className="px-4 py-3">Materia</th>
                <th className="px-4 py-3">Tipo</th>
                <th className="px-4 py-3">Stato</th>
                <th className="px-4 py-3">Versione</th>
                <th className="px-4 py-3">Dimensione</th>
                <th className="px-4 py-3">Pagine</th>
                <th className="px-4 py-3">Brani</th>
                <th className="px-4 py-3 text-right">Azioni</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {documents.map((doc) => (
                <tr key={doc.id} className="transition hover:bg-slate-50/70">
                  <td className="max-w-[340px] px-5 py-3.5 sm:px-6">
                    <div className="flex items-center gap-2.5">
                      <FileTypeIcon type={doc.file_type} />
                      <div className="min-w-0">
                        <p className="truncate font-medium text-slate-800" title={doc.filename}>
                          {doc.filename}
                        </p>
                        {doc.error && (
                          <p className="truncate text-xs text-orange-600" title={doc.error}>
                            {doc.error}
                          </p>
                        )}
                        {doc.summary && (
                          <p className="mt-1 line-clamp-2 text-xs text-slate-500" title={doc.summary}>
                            {doc.summary}
                          </p>
                        )}
                        {doc.summary_focus && (
                          <p className="text-[11px] text-brand-600">
                            Obiettivo: {doc.summary_focus}
                          </p>
                        )}
                        {doc.tags && doc.tags.length > 0 && (
                          <div className="mt-1.5 flex flex-wrap gap-1">
                            {doc.tags.slice(0, 4).map((tag) => (
                              <span
                                key={tag}
                                className="rounded-md bg-brand-50 px-1.5 py-0.5 text-[10px] font-medium text-brand-700"
                              >
                                {tag}
                              </span>
                            ))}
                          </div>
                        )}
                        {doc.used_ocr && (
                          <p className="text-xs text-slate-400">OCR applicato</p>
                        )}
                      </div>
                    </div>
                  </td>
                  <td className="px-4 py-3.5 text-slate-600">
                    {doc.project_name || "—"}
                  </td>
                  <td className="px-4 py-3.5">
                    <span className="rounded-md bg-slate-100 px-2 py-1 text-xs font-semibold text-slate-600">
                      {typeLabel(doc.file_type)}
                    </span>
                  </td>
                  <td className="px-4 py-3.5">
                    <div className="flex flex-col items-start gap-1">
                      <StatusBadge status={doc.status} />
                      {doc.finding_count > 0 && (
                        <span className="flex items-center gap-1 text-xs text-orange-600">
                          <ShieldAlert size={12} />
                          {doc.finding_count} rilevamenti
                        </span>
                      )}
                    </div>
                  </td>
                  <td className="px-4 py-3.5 text-slate-600">v{doc.version}</td>
                  <td className="whitespace-nowrap px-4 py-3.5 text-slate-600">
                    {formatBytes(doc.size_bytes)}
                  </td>
                  <td className="px-4 py-3.5 text-slate-600">{doc.page_count || "—"}</td>
                  <td className="px-4 py-3.5 text-slate-600">{doc.chunk_count}</td>
                  <td className="px-4 py-3.5">
                    <div className="flex justify-end gap-1">
                      {doc.status === "needs_review" && (
                        <button
                          type="button"
                          onClick={() => onAcknowledge(doc)}
                          disabled={busyId === doc.id}
                          title="Ho verificato: indicizza comunque"
                          aria-label={`Conferma revisione di ${doc.filename}`}
                          className="rounded-lg p-2 text-orange-600 transition hover:bg-orange-50 disabled:opacity-50"
                        >
                          <CheckCircle2 size={17} />
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => onPreview(doc)}
                        aria-label={`Anteprima e chat di ${doc.filename}`}
                        title="Leggi e chiedi a questo appunto"
                        className="rounded-lg p-2 text-slate-400 transition hover:bg-brand-50 hover:text-brand-700"
                      >
                        <Eye size={17} />
                      </button>
                      <button
                        type="button"
                        onClick={() => onRename(doc)}
                        disabled={busyId === doc.id}
                        aria-label={`Rinomina ${doc.filename}`}
                        title="Rinomina"
                        className="rounded-lg p-2 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700 disabled:opacity-50"
                      >
                        <Pencil size={16} />
                      </button>
                      <button
                        type="button"
                        onClick={() => onVersions(doc)}
                        disabled={busyId === doc.id}
                        aria-label={`Cronologia di ${doc.filename}`}
                        title="Versioni precedenti"
                        className="rounded-lg p-2 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700 disabled:opacity-50"
                      >
                        <History size={17} />
                      </button>
                      <button
                        type="button"
                        onClick={() => onAcl(doc)}
                        aria-label={`Permessi di ${doc.filename}`}
                        title="Condividi con la classe"
                        className="rounded-lg p-2 text-slate-400 transition hover:bg-brand-50 hover:text-brand-700"
                      >
                        <Users size={16} />
                      </button>
                      <button
                        type="button"
                        onClick={() => onDelete(doc)}
                        disabled={busyId === doc.id}
                        aria-label={`Elimina ${doc.filename}`}
                        title="Elimina appunto"
                        className="rounded-lg p-2 text-slate-400 transition hover:bg-red-50 hover:text-red-600 disabled:opacity-50"
                      >
                        <Trash2 size={17} />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
