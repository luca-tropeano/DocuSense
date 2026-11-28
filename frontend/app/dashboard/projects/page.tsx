"use client";

import { useCallback, useEffect, useState } from "react";
import { FolderKanban, Plus, Trash2, Users } from "lucide-react";
import Alert from "@/components/Alert";
import Spinner from "@/components/Spinner";
import { api, MessageResponse } from "@/lib/api";
import { formatDate } from "@/lib/format";
import type { Project, ProjectMember } from "@/lib/types";

export default function ProjectsPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [selected, setSelected] = useState<Project | null>(null);
  const [members, setMembers] = useState<ProjectMember[]>([]);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.projects.list();
      setProjects(data);
      setSelected((current) =>
        current ? (data.find((item) => item.id === current.id) ?? data[0] ?? null) : (data[0] ?? null),
      );
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Caricamento progetti non riuscito.");
    } finally {
      setLoading(false);
    }
  }, []);

  const loadMembers = useCallback(async (projectId: string) => {
    try {
      setMembers(await api.projects.members(projectId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Compagni non disponibili.");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (selected) void loadMembers(selected.id);
    else setMembers([]);
  }, [selected, loadMembers]);

  async function createProject(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!name.trim()) return;
    setBusy(true);
    try {
      const project = await api.projects.create(name, description);
      setProjects((current) => [project, ...current]);
      setSelected(project);
      setName("");
      setDescription("");
      setNotice(`Progetto “${project.name}” creato.`);
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Creazione non riuscita.");
    } finally {
      setBusy(false);
    }
  }

  async function addMember(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected || !email.trim()) return;
    setBusy(true);
    try {
      setMembers(await api.projects.addMember(selected.id, email.trim()));
      setEmail("");
      setNotice("Membro aggiunto al progetto.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Aggiunta non riuscita.");
    } finally {
      setBusy(false);
    }
  }

  async function removeMember(userId: string) {
    if (!selected) return;
    setBusy(true);
    try {
      await api.projects.removeMember(selected.id, userId);
      setMembers((current) => current.filter((item) => item.user_id !== userId));
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Rimozione non riuscita.");
    } finally {
      setBusy(false);
    }
  }

  async function removeProject() {
    if (!selected) return;
    if (!window.confirm(`Eliminare il progetto “${selected.name}”?`)) return;
    setBusy(true);
    try {
      const response: MessageResponse = await api.projects.delete(selected.id);
      setNotice(response.message);
      setSelected(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Eliminazione non riuscita.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold tracking-tight text-slate-900">Materie e gruppi di studio</h2>
        <p className="mt-1 text-sm text-slate-500">
          Organizza gli appunti per materia e condividili con la classe o i compagni.
        </p>
      </div>

      {error && <Alert variant="error" message={error} onClose={() => setError("")} />}
      {notice && <Alert variant="success" message={notice} onClose={() => setNotice("")} />}

      <div className="grid gap-6 lg:grid-cols-3">
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
          <h3 className="mb-4 flex items-center gap-2 text-base font-semibold text-slate-900">
            <FolderKanban size={18} className="text-brand-600" />
            Le tue materie
          </h3>
          {loading ? (
            <Spinner label="Caricamento materie…" />
          ) : projects.length === 0 ? (
            <p className="text-sm text-slate-500">Nessuna materia creata.</p>
          ) : (
            <div className="space-y-2">
              {projects.map((project) => (
                <button
                  key={project.id}
                  type="button"
                  onClick={() => setSelected(project)}
                  className={`w-full rounded-xl border px-3 py-3 text-left transition ${
                    selected?.id === project.id
                      ? "border-brand-400 bg-brand-50"
                      : "border-slate-200 hover:border-brand-200 hover:bg-slate-50"
                  }`}
                >
                  <p className="truncate text-sm font-semibold text-slate-800">{project.name}</p>
                  <p className="mt-0.5 text-xs text-slate-500">
                    {project.document_count} appunti · {project.member_count} persone
                  </p>
                </button>
              ))}
            </div>
          )}

          <form onSubmit={(event) => void createProject(event)} className="mt-5 space-y-2 border-t border-slate-100 pt-4">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Nuova materia</p>
            <input
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="Es. Matematica — Analisi 1"
              className="input-field"
            />
            <input
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              placeholder="Descrizione (facoltativa)"
              className="input-field"
            />
            <button type="submit" disabled={busy || !name.trim()} className="btn-primary w-full">
              <Plus size={16} />
              Crea materia
            </button>
          </form>
        </section>

        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card lg:col-span-2">
          {!selected ? (
            <div className="flex h-full min-h-64 flex-col items-center justify-center text-center">
              <Users size={28} className="text-slate-300" />
              <p className="mt-3 text-sm text-slate-500">Seleziona una materia per invitare i compagni.</p>
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
                <div>
                  <h3 className="text-lg font-semibold text-slate-900">{selected.name}</h3>
                  <p className="mt-0.5 text-xs text-slate-500">
                    Creato il {formatDate(selected.created_at)} · {selected.document_count} appunti
                  </p>
                  {selected.description && (
                    <p className="mt-2 text-sm text-slate-600">{selected.description}</p>
                  )}
                </div>
                <button type="button" onClick={() => void removeProject()} disabled={busy} className="btn-ghost text-red-600">
                  <Trash2 size={16} />
                  Elimina materia
                </button>
              </div>

              <div className="mt-5">
                <h4 className="mb-3 text-sm font-semibold text-slate-800">Compagni di studio</h4>
                <div className="space-y-2">
                  {members.map((member) => (
                    <div
                      key={member.user_id}
                      className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 px-3 py-2.5"
                    >
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm font-medium text-slate-800">
                          {member.full_name || member.email}
                        </p>
                        <p className="truncate text-xs text-slate-500">{member.email}</p>
                      </div>
                      <span className="rounded-md bg-slate-100 px-2 py-1 text-[11px] font-semibold uppercase text-slate-600">
                        {member.role === "owner" ? "Responsabile" : "Compagno"}
                      </span>
                      {member.role !== "owner" && (
                        <button
                          type="button"
                          onClick={() => void removeMember(member.user_id)}
                          disabled={busy}
                          aria-label={`Rimuovi ${member.email}`}
                          className="rounded-lg p-2 text-slate-400 transition hover:bg-red-50 hover:text-red-600 disabled:opacity-50"
                        >
                          <Trash2 size={15} />
                        </button>
                      )}
                    </div>
                  ))}
                </div>

                {selected.is_owner && (
                  <form onSubmit={(event) => void addMember(event)} className="mt-4 flex flex-col gap-2 sm:flex-row">
                    <input
                      type="email"
                      value={email}
                      onChange={(event) => setEmail(event.target.value)}
                      placeholder="Email del compagno da invitare"
                      className="input-field flex-1"
                    />
                    <button type="submit" disabled={busy || !email.trim()} className="btn-primary">
                      <Plus size={16} />
                      Invita compagno
                    </button>
                  </form>
                )}
              </div>
            </>
          )}
        </section>
      </div>
    </div>
  );
}
