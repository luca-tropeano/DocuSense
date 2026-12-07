"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import type { Document, JobProgress, Project } from "@/lib/types";

export const MAX_SIZE = 50 * 1024 * 1024;
export const ACCEPTED = ".pdf,.docx,.xlsx,.txt";

export type UploadMessage = {
  type: "success" | "error";
  text: string;
};

export function useDocuments() {
  const [documents, setDocuments] = useState<Document[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProject, setSelectedProject] = useState("");
  const [newProjectName, setNewProjectName] = useState("");
  const [creatingProject, setCreatingProject] = useState(false);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [uploading, setUploading] = useState(false);
  const [uploadMessage, setUploadMessage] = useState<UploadMessage | null>(null);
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

  const uploadFile = useCallback(
    async (file: File) => {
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
    },
    [focus, loadDocuments, loadProjects, selectedProject],
  );

  const createProject = useCallback(async () => {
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
  }, [newProjectName]);

  const acknowledge = useCallback(
    async (doc: Document) => {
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
    },
    [loadDocuments],
  );

  const rename = useCallback(
    async (doc: Document) => {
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
    },
    [loadDocuments],
  );

  const showVersions = useCallback(async (doc: Document) => {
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
  }, []);

  const restore = useCallback(
    async (doc: Document) => {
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
    },
    [loadDocuments],
  );

  const handleDelete = useCallback(
    async (doc: Document) => {
      const confirmed = window.confirm(
        `Eliminare “${doc.filename}”? I suoi contenuti indicizzati verranno rimossi definitivamente.`,
      );
      if (!confirmed) return;
      setBusyId(doc.id);
      try {
        await api.documents.delete(doc.id);
        setDocuments((current) => current.filter((item) => item.id !== doc.id));
        setVersionsDoc((current) => (current?.id === doc.id ? null : current));
        await loadProjects();
      } catch (err) {
        setUploadMessage({
          type: "error",
          text: err instanceof Error ? err.message : "Eliminazione non riuscita.",
        });
      } finally {
        setBusyId(null);
      }
    },
    [loadProjects],
  );

  return {
    documents,
    projects,
    selectedProject,
    setSelectedProject,
    newProjectName,
    setNewProjectName,
    creatingProject,
    loading,
    loadError,
    uploading,
    uploadMessage,
    setUploadMessage,
    busyId,
    versionsDoc,
    setVersionsDoc,
    versions,
    aclDoc,
    setAclDoc,
    focus,
    setFocus,
    activeJob,
    previewDoc,
    setPreviewDoc,
    inputRef,
    loadDocuments,
    loadProjects,
    needsPolling,
    uploadFile,
    createProject,
    acknowledge,
    rename,
    showVersions,
    restore,
    handleDelete,
  };
}
