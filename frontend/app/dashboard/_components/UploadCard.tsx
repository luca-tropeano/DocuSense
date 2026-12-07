"use client";

import { useState } from "react";
import { FolderKanban, UploadCloud } from "lucide-react";
import Alert from "@/components/Alert";
import Spinner from "@/components/Spinner";
import type { JobProgress, Project } from "@/lib/types";
import { ACCEPTED, type UploadMessage } from "../_hooks/useDocuments";

type Props = {
  focus: string;
  onFocusChange: (value: string) => void;
  projects: Project[];
  selectedProject: string;
  onSelectedProjectChange: (value: string) => void;
  newProjectName: string;
  onNewProjectNameChange: (value: string) => void;
  creatingProject: boolean;
  onCreateProject: () => void;
  uploading: boolean;
  activeJob: JobProgress | null;
  uploadMessage: UploadMessage | null;
  onCloseMessage: () => void;
  onFile: (file: File) => void;
  inputRef: React.RefObject<HTMLInputElement | null>;
};

export default function UploadCard({
  focus,
  onFocusChange,
  projects,
  selectedProject,
  onSelectedProjectChange,
  newProjectName,
  onNewProjectNameChange,
  creatingProject,
  onCreateProject,
  uploading,
  activeJob,
  uploadMessage,
  onCloseMessage,
  onFile,
  inputRef,
}: Props) {
  const [dragging, setDragging] = useState(false);

  function handleDrop(event: React.DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    if (uploading) return;
    const file = event.dataTransfer.files?.[0];
    if (file) onFile(file);
  }

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
      <div className="mb-4 flex items-center gap-2">
        <UploadCloud size={19} className="text-brand-600" />
        <h3 className="text-base font-semibold text-slate-900">Carica appunti e dispense</h3>
      </div>

      <div className="mb-4 grid gap-3 sm:grid-cols-2">
        <label className="block text-sm sm:col-span-2">
          <span className="mb-1 block font-medium text-slate-700">
            Su cosa vuoi concentrarti?{" "}
            <span className="font-normal text-slate-400">(facoltativo)</span>
          </span>
          <input
            value={focus}
            onChange={(event) => onFocusChange(event.target.value)}
            placeholder="Es. teorema di Pitagora, date della Rivoluzione francese, formula dell’area"
            className="input-field"
          />
        </label>
        <label className="block text-sm">
          <span className="mb-1 block font-medium text-slate-700">Materia / corso</span>
          <select
            value={selectedProject}
            onChange={(event) => onSelectedProjectChange(event.target.value)}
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
              onChange={(event) => onNewProjectNameChange(event.target.value)}
              placeholder="Es. Biologia — Fotosintesi"
              className="input-field"
            />
          </label>
          <button
            type="button"
            onClick={onCreateProject}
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
            if (file) onFile(file);
          }}
        />
      </div>

      {uploadMessage && (
        <Alert
          variant={uploadMessage.type}
          message={uploadMessage.text}
          onClose={onCloseMessage}
          className="mt-4"
        />
      )}
    </section>
  );
}
