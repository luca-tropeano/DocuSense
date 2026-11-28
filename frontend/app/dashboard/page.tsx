"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Eye,
  FileSpreadsheet,
  FileText,
  FolderKanban,
  FolderOpen,
  History,
  Layers3,
  Pencil,
  RotateCcw,
  ShieldAlert,
  Trash2,
  UploadCloud,
  Users,
} from "lucide-react";
import Alert from "@/components/Alert";
import DocumentAclDialog from "@/components/DocumentAclDialog";
import DocumentChatPanel from "@/components/DocumentChatPanel";
import Spinner from "@/components/Spinner";
import StatCard from "@/components/StatCard";
import StatusBadge from "@/components/StatusBadge";
import { api } from "@/lib/api";
import { formatBytes, formatDate, typeLabel } from "@/lib/format";
import type { Document, JobProgress, Project } from "@/lib/types";

const MAX_SIZE = 50 * 1024 * 1024;
const ACCEPTED = ".pdf,.docx,.xlsx,.txt";

function FileTypeIcon({ type }: { type: Document["file_type"] }) {
  if (type === "xlsx")
    return <FileSpreadsheet size={18} className="text-emerald-600" />;
  if (type === "docx")
    return <FileText size={18} className="text-sky-600" />;
  if (type === "txt")
    return <FileText size={18} className="text-slate-500" />;
  return <FileText size={18} className="text-red-500" />;
}

export default function DashboardPage() {
  const [documents, setDocuments] = useState<Document[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProject, setSelectedProject] = useState("");
  const [newProjectName, setNewProjectName] = useState("");
  const [creatingProject, setCreatingProject] = useState(false);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [uploading, setUploading] = useState(false);
  const [uploadMessage, setUploadMessage] = useState<{
    type: "success" | "error";
    text: string;
  } | null>(null);
  const [dragging, setDragging] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [versionsDoc, setVersionsDoc] = useState<Document | null>(null);
  const [versions, setVersions] = useState<Document[]>([]);
  const [aclDoc, setAclDoc] = useState<Document | null>(null);
  const [focus, setFocus] = useState("");
  const [activeJob, setActiveJob] = useState<JobProgress | null>(null);
  const [previewDoc, setPreviewDoc] = useState<Document | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const loadDocuments = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      setDocuments(await api.documents.list());
      setLoadError("");
    } catch (err) {
      setLoadError(
        err instanceof Error ? err.message : "Caricamento documenti non riuscito.",
      );
    } finally {
      if (!silent) setLoading(false);
    }
  }, []);

  const loadProjects = useCallback(async () => {
    try {
      setProjects(await api.projects.list());
    } catch {
      // I progetti sono opzionali: non blocchiamo la dashboard.
    }
  }, []);

  useEffect(() => {
    void loadDocuments();
    void loadProjects();
  }, [loadDocuments, loadProjects]);

  const needsPolling = documents.some(
    (doc) =>
      doc.status === "pending" ||
      doc.status === "processing" ||
      doc.status === "needs_review",
  );

  useEffect(() => {
    if (!needsPolling) return;
    const timer = window.setInterval(() => {
      void loadDocuments(true);
    }, 4000);
    return () => window.clearInterval(timer);
  }, [needsPolling, loadDocuments]);

  const activeJobId = activeJob?.id;
  const activeJobStatus = activeJob?.status;
  useEffect(() => {
    if (!activeJobId || activeJobStatus === "done" || activeJobStatus === "failed") return;
    const timer = window.setInterval(() => {
      void api.jobs
        .get(activeJobId)
        .then((job) => {
          setActiveJob(job);
          void loadDocuments(true);
        })
        .catch(() => undefined);
    }, 1500);
    return () => window.clearInterval(timer);
  }, [activeJobId, activeJobStatus, loadDocuments]);

  async function uploadFile(file: File) {
    setUploadMessage(null);
    if (!/\.(pdf|docx|xlsx|txt)$/i.test(file.name)) {
      setUploadMessage({
        type: "error",
        text: "Formato non supportato. Carica un file PDF, Word (.docx), Excel (.xlsx) o testo (.txt).",
      });
      return;
    }
    if (file.size > MAX_SIZE) {
      setUploadMessage({
        type: "error",
        text: "Il file supera il limite massimo di 50 MB.",
      });
      return;
    }
    setUploading(true);
    try {
      const created = await api.documents.upload(
        file,
        selectedProject || null,
        focus,
      );
      if (created.job_id) {
        setActiveJob({
          id: created.job_id,
          kind: "process",
          status: "queued",
          progress: 0,
          message: "In coda",
          document_id: created.id,
          error: null,
          created_at: new Date().toISOString(),
          finished_at: null,
        });
      }
      setUploadMessage({
        type: "success",
        text: `“${created.filename}” caricato${created.version > 1 ? ` come versione ${created.version}` : ""}. L'elaborazione è in coda.`,
      });
      await loadDocuments(true);
      await loadProjects();
    } catch (err) {
      setUploadMessage({
        type: "error",
        text: err instanceof Error ? err.message : "Caricamento non riuscito.",
      });
    } finally {
      setUploading(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  async function createProject() {
    const name = newProjectName.trim();
    if (!name) return;
    setCreatingProject(true);
    try {
      const project = await api.projects.create(name);
      setProjects((current) => [project, ...current]);
      setSelectedProject(project.id);
      setNewProjectName("");
      setUploadMessage({
        type: "success",
        text: `Progetto “${project.name}” creato.`,
      });
    } catch (err) {
      setUploadMessage({
        type: "error",
        text: err instanceof Error ? err.message : "Creazione progetto non riuscita.",
      });
    } finally {
      setCreatingProject(false);
    }
  }

  async function acknowledge(doc: Document) {
    setBusyId(doc.id);
    try {
      await api.documents.acknowledgeSecurity(doc.id);
      setUploadMessage({
        type: "success",
        text: "Revisione confermata: indicizzazione avviata.",
      });
      await loadDocuments(true);
    } catch (err) {
      setUploadMessage({
        type: "error",
        text: err instanceof Error ? err.message : "Operazione non riuscita.",
      });
    } finally {
      setBusyId(null);
    }
  }

  async function rename(doc: Document) {
    const filename = window.prompt("Nuovo nome del documento", doc.filename);
    if (!filename || filename === doc.filename) return;
    setBusyId(doc.id);
    try {
      await api.documents.rename(doc.id, filename);
      await loadDocuments(true);
    } catch (err) {
      setUploadMessage({
        type: "error",
        text: err instanceof Error ? err.message : "Rinomina non riuscita.",
      });
    } finally {
      setBusyId(null);
    }
  }

  async function showVersions(doc: Document) {
    setBusyId(doc.id);
    try {
      setVersions(await api.documents.versions(doc.id));
      setVersionsDoc(doc);
    } catch (err) {
      setUploadMessage({
        type: "error",
        text: err instanceof Error ? err.message : "Cronologia non disponibile.",
      });
    } finally {
      setBusyId(null);
    }
  }

  async function restore(doc: Document) {
    setBusyId(doc.id);
    try {
      await api.documents.restore(doc.id);
      await loadDocuments(true);
      setVersions(await api.documents.versions(doc.id));
    } catch (err) {
      setUploadMessage({
        type: "error",
        text: err instanceof Error ? err.message : "Ripristino non riuscito.",
      });
    } finally {
      setBusyId(null);
    }
  }

  async function handleDelete(doc: Document) {
    const confirmed = window.confirm(
      `Eliminare “${doc.filename}”? I suoi contenuti indicizzati verranno rimossi definitivamente.`,
    );
    if (!confirmed) return;
    setBusyId(doc.id);
    try {
      await api.documents.delete(doc.id);
      setDocuments((current) => current.filter((item) => item.id !== doc.id));
      if (versionsDoc?.id === doc.id) setVersionsDoc(null);
      await loadProjects();
    } catch (err) {
      setUploadMessage({
        type: "error",
        text: err instanceof Error ? err.message : "Eliminazione non riuscita.",
      });
    } finally {
      setBusyId(null);
    }
  }

  function handleDrop(event: React.DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    if (uploading) return;
    const file = event.dataTransfer.files?.[0];
    if (file) void uploadFile(file);
  }

  const readyCount = documents.filter((doc) => doc.status === "ready").length;
  const reviewCount = documents.filter((doc) => doc.status === "needs_review").length;
  const failedCount = documents.filter((doc) => doc.status === "failed").length;
  const chunkCount = documents.reduce((sum, doc) => sum + (doc.chunk_count || 0), 0);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold tracking-tight text-slate-900">
            La tua area di studio
          </h2>
          <p className="mt-1 text-sm text-slate-500">
            Organizza appunti e dispense per materia, ripassa e fai domande con citazioni ai tuoi materiali.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadDocuments()}
          className="btn-ghost"
          disabled={loading}
        >
          Aggiorna
        </button>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Appunti" value={documents.length} icon={FolderOpen} hint="Versioni correnti" />
        <StatCard label="Brani cercabili" value={chunkCount} icon={Layers3} hint="Paragrafi e pagine indicizzati" tone="slate" />
        <StatCard label="Pronti" value={readyCount} icon={CheckCircle2} hint="Appunti utilizzabili" tone="emerald" />
        <StatCard
          label={reviewCount ? "Da verificare" : "Da controllare"}
          value={reviewCount || failedCount}
          icon={reviewCount ? ShieldAlert : AlertTriangle}
          hint={reviewCount ? "Rilevamenti di sicurezza" : "Appunti da ricontrollare"}
          tone={reviewCount ? "amber" : "red"}
        />
      </div>

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
        <div className="mb-4 flex items-center gap-2">
          <UploadCloud size={19} className="text-brand-600" />
          <h3 className="text-base font-semibold text-slate-900">Carica appunti e dispense</h3>
        </div>

        <div className="mb-4 grid gap-3 sm:grid-cols-2">
          <label className="block text-sm sm:col-span-2">
            <span className="mb-1 block font-medium text-slate-700">
              Su cosa vuoi concentrarti? <span className="font-normal text-slate-400">(facoltativo)</span>
            </span>
            <input
              value={focus}
              onChange={(event) => setFocus(event.target.value)}
              placeholder="Es. teorema di Pitagora, date della Rivoluzione francese, formula dell’area"
              className="input-field"
            />
          </label>
          <label className="block text-sm">
            <span className="mb-1 block font-medium text-slate-700">Materia / corso</span>
            <select
              value={selectedProject}
              onChange={(event) => setSelectedProject(event.target.value)}
              className="input-field"
            >
              <option value="">Nessuna materia</option>
              {projects.map((project) => (
                <option key={project.id} value={project.id}>
                  {project.name}
                </option>
              ))}
            </select>
          </label>
          <div className="flex items-end gap-2">
            <label className="block flex-1 text-sm">
              <span className="mb-1 block font-medium text-slate-700">Nuova materia</span>
              <input
                value={newProjectName}
                onChange={(event) => setNewProjectName(event.target.value)}
                placeholder="Es. Biologia — Fotosintesi"
                className="input-field"
              />
            </label>
            <button
              type="button"
              onClick={() => void createProject()}
              disabled={creatingProject || !newProjectName.trim()}
              className="btn-ghost whitespace-nowrap"
            >
              <FolderKanban size={16} />
              Crea materia
            </button>
          </div>
        </div>

        <div
          onDragOver={(event) => {
            event.preventDefault();
            if (!uploading) setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={handleDrop}
          onClick={() => !uploading && inputRef.current?.click()}
          role="button"
          tabIndex={0}
          onKeyDown={(event) => {
            if ((event.key === "Enter" || event.key === " ") && !uploading) {
              event.preventDefault();
              inputRef.current?.click();
            }
          }}
          className={`flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-9 text-center transition ${
            dragging
              ? "border-brand-500 bg-brand-50"
              : "border-slate-300 bg-slate-50/60 hover:border-brand-400 hover:bg-brand-50/40"
          } ${uploading ? "pointer-events-none opacity-70" : ""}`}
        >
          {uploading ? (
            <>
              <Spinner size={30} />
              <p className="mt-3 text-sm font-medium text-slate-700">
                Caricamento e preparazione in corso…
              </p>
            </>
          ) : activeJob && activeJob.status !== "done" && activeJob.status !== "failed" ? (
            <div className="w-full max-w-md">
              <p className="text-sm font-medium text-slate-700">
                {activeJob.message || "Preparazione in corso…"}
              </p>
              <div className="mt-3 h-2 w-full overflow-hidden rounded-full bg-slate-200">
                <div
                  className="h-full rounded-full bg-brand-600 transition-all"
                  style={{ width: `${Math.max(0, Math.min(100, activeJob.progress))}%` }}
                />
              </div>
              <p className="mt-1 text-xs text-slate-500" aria-live="polite">
                {activeJob.progress}% · preparazione in corso
              </p>
            </div>
          ) : (
            <>
              <span className="flex h-12 w-12 items-center justify-center rounded-xl bg-white text-brand-600 shadow-sm ring-1 ring-slate-200">
                <UploadCloud size={24} />
              </span>
              <p className="mt-3 text-sm font-medium text-slate-800">
                Trascina qui i tuoi appunti o <span className="text-brand-600">sfoglia</span>
              </p>
              <p className="mt-1 text-xs text-slate-500">
                PDF, Word (.docx), Excel (.xlsx), TXT o dispense scansionate · max 50 MB
              </p>
            </>
          )}
          <input
            ref={inputRef}
            type="file"
            accept={ACCEPTED}
            className="hidden"
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) void uploadFile(file);
            }}
          />
        </div>

        {uploadMessage && (
          <Alert
            variant={uploadMessage.type}
            message={uploadMessage.text}
            onClose={() => setUploadMessage(null)}
            className="mt-4"
          />
        )}
      </section>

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
            <button
              type="button"
              onClick={() => inputRef.current?.click()}
              className="btn-primary mt-5"
            >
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
                            onClick={() => void acknowledge(doc)}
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
                          onClick={() => setPreviewDoc(doc)}
                          aria-label={`Anteprima e chat di ${doc.filename}`}
                          title="Leggi e chiedi a questo appunto"
                          className="rounded-lg p-2 text-slate-400 transition hover:bg-brand-50 hover:text-brand-700"
                        >
                          <Eye size={17} />
                        </button>
                        <button
                          type="button"
                          onClick={() => void rename(doc)}
                          disabled={busyId === doc.id}
                          aria-label={`Rinomina ${doc.filename}`}
                          title="Rinomina"
                          className="rounded-lg p-2 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700 disabled:opacity-50"
                        >
                          <Pencil size={16} />
                        </button>
                        <button
                          type="button"
                          onClick={() => void showVersions(doc)}
                          disabled={busyId === doc.id}
                          aria-label={`Cronologia di ${doc.filename}`}
                          title="Versioni precedenti"
                          className="rounded-lg p-2 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700 disabled:opacity-50"
                        >
                          <History size={17} />
                        </button>
                        <button
                          type="button"
                          onClick={() => setAclDoc(doc)}
                          aria-label={`Permessi di ${doc.filename}`}
                          title="Condividi con la classe"
                          className="rounded-lg p-2 text-slate-400 transition hover:bg-brand-50 hover:text-brand-700"
                        >
                          <Users size={16} />
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleDelete(doc)}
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

      {versionsDoc && (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
          <div className="mb-4 flex items-center justify-between gap-3">
            <div>
              <h3 className="text-base font-semibold text-slate-900">
                Versioni di {versionsDoc.filename}
              </h3>
              <p className="mt-0.5 text-xs text-slate-500">
                {versions.length} versioni disponibili
              </p>
            </div>
            <button type="button" onClick={() => setVersionsDoc(null)} className="btn-ghost">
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
                    onClick={() => void restore(version)}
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
      )}

      {aclDoc && (
        <DocumentAclDialog document={aclDoc} onClose={() => setAclDoc(null)} />
      )}

      {previewDoc && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 sm:p-8">
          <div className="h-full max-h-[860px] w-full max-w-6xl">
            <DocumentChatPanel
              documentId={previewDoc.id}
              onClose={() => setPreviewDoc(null)}
            />
          </div>
        </div>
      )}
    </div>
  );
}
