"use client";

import { MessageSquareText, Plus, Trash2 } from "lucide-react";
import Spinner from "@/components/Spinner";
import { formatDate } from "@/lib/format";
import type { ChatSession } from "@/lib/types";

type Props = {
  sessions: ChatSession[];
  activeId: string | null;
  loading: boolean;
  creating: boolean;
  onCreate: () => void;
  onSelect: (session: ChatSession) => void;
  onDelete: (id: string, title: string) => void;
};

export default function SessionList({
  sessions,
  activeId,
  loading,
  creating,
  onCreate,
  onSelect,
  onDelete,
}: Props) {
  return (
    <aside className="flex min-h-0 flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-card">
      <div className="border-b border-slate-200 p-4">
        <button type="button" onClick={onCreate} className="btn-primary w-full" disabled={creating}>
          {creating ? <Spinner size={17} /> : <Plus size={18} />}
          Nuova chat di studio
        </button>
      </div>
      <div className="flex-1 overflow-y-auto p-2">
        {loading ? (
          <div className="flex justify-center py-10">
            <Spinner label="Caricamento chat…" />
          </div>
        ) : sessions.length === 0 ? (
          <p className="px-3 py-6 text-center text-sm text-slate-500">
            Nessuna chat di studio presente.
          </p>
        ) : (
          <ul className="space-y-1">
            {sessions.map((session) => (
              <li key={session.id}>
                <div
                  className={`group flex items-center gap-1 rounded-xl px-2 py-2 transition ${
                    session.id === activeId
                      ? "bg-brand-50 ring-1 ring-brand-100"
                      : "hover:bg-slate-50"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => onSelect(session)}
                    className="flex min-w-0 flex-1 items-start gap-2 text-left"
                  >
                    <MessageSquareText
                      size={16}
                      className={`mt-0.5 shrink-0 ${session.id === activeId ? "text-brand-600" : "text-slate-400"}`}
                    />
                    <span className="min-w-0">
                      <span
                        className={`block truncate text-sm font-medium ${session.id === activeId ? "text-brand-800" : "text-slate-700"}`}
                      >
                        {session.title}
                      </span>
                      <span className="block text-[11px] text-slate-400">
                        {formatDate(session.updated_at)}
                      </span>
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={() => onDelete(session.id, session.title)}
                    aria-label={`Elimina ${session.title}`}
                    title="Elimina conversazione"
                    className="rounded-lg p-1.5 text-slate-400 opacity-60 transition hover:bg-red-50 hover:text-red-600 group-hover:opacity-100"
                  >
                    <Trash2 size={15} />
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </aside>
  );
}
