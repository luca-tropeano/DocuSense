"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  ArrowUp,
  Eye,
  FileText,
  MessageSquareText,
  Plus,
  Send,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
  Trash2,
} from "lucide-react";
import Alert from "@/components/Alert";
import DocumentChatPanel from "@/components/DocumentChatPanel";
import Spinner from "@/components/Spinner";
import { api, streamChatMessage } from "@/lib/api";
import { formatDate, locationLabel, scorePercent } from "@/lib/format";
import type { ChatMessage, ChatSession, ChatScope, Citation, Document } from "@/lib/types";

function renderContent(
  content: string,
  citations: Citation[],
  onOpen: (citation: Citation) => void,
) {
  const pieces: React.ReactNode[] = [];
  const pattern = /\[(\d+)\]/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;

  while ((match = pattern.exec(content)) !== null) {
    if (match.index > lastIndex) {
      pieces.push(
        <span key={`text-${lastIndex}`}>{content.slice(lastIndex, match.index)}</span>,
      );
    }
    const number = Number(match[1]);
    const byMarker = citations.findIndex((citation) => citation.marker === number);
    const index = byMarker >= 0 ? byMarker : number - 1;
    const valid = index >= 0 && index < citations.length;
    pieces.push(
      <button
        key={`cite-${match.index}`}
        type="button"
        title={valid ? `Apri ${citations[index].document_filename}` : "Fonte non disponibile"}
        onClick={() => {
          if (valid) onOpen(citations[index]);
        }}
        className="mx-0.5 inline-flex h-5 min-w-5 items-center justify-center rounded-md bg-brand-600 px-1.5 align-middle text-[11px] font-semibold text-white transition hover:bg-brand-700"
      >
        {number}
      </button>,
    );
    lastIndex = match.index + match[0].length;
  }

  if (lastIndex < content.length) {
    pieces.push(<span key={`text-${lastIndex}`}>{content.slice(lastIndex)}</span>);
  }

  return pieces;
}

export default function ChatPage() {
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [loadingSessions, setLoadingSessions] = useState(true);
  const [loadingMessages, setLoadingMessages] = useState(false);
  const [sending, setSending] = useState(false);
  const [streamingId, setStreamingId] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");
  const [input, setInput] = useState("");
  const [documents, setDocuments] = useState<Document[]>([]);
  const [scopeDocumentId, setScopeDocumentId] = useState("");
  const [preview, setPreview] = useState<{
    documentId: string;
    page: number | null;
  } | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const scope: ChatScope | undefined = scopeDocumentId
    ? {
        document_id: scopeDocumentId,
        tags: documents.find((item) => item.id === scopeDocumentId)?.tags ?? [],
      }
    : undefined;

  function openSource(citation: Citation) {
    setPreview({
      documentId: citation.document_id,
      page: citation.page_number ?? null,
    });
  }

  async function sendFeedback(message: ChatMessage, rating: -1 | 1) {
    try {
      await api.chat.feedback(message.id, rating);
      setMessages((current) =>
        current.map((item) =>
          item.id === message.id ? { ...item, my_feedback: rating } : item,
        ),
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Feedback non salvato.",
      );
    }
  }

  const loadSessions = useCallback(async () => {
    setLoadingSessions(true);
    try {
      const data = await api.chat.listSessions();
      setSessions(data);
      const chosen =
        activeId && data.some((item) => item.id === activeId)
          ? activeId
          : (data[0]?.id ?? null);
      setActiveId(chosen);
      const fromUrl =
        typeof window === "undefined"
          ? null
          : new URLSearchParams(window.location.search).get("document_id");
      setScopeDocumentId(
        fromUrl || data.find((item) => item.id === chosen)?.document_id || "",
      );
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Caricamento chat non riuscito.");
    } finally {
      setLoadingSessions(false);
    }
  }, [activeId]);

  useEffect(() => {
    void loadSessions();
  }, [loadSessions]);

  useEffect(() => {
    let active = true;
    api.documents
      .list()
      .then((data) => {
        if (active) setDocuments(data.filter((item) => item.status === "ready"));
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!activeId) {
      setMessages([]);
      return;
    }
    let active = true;
    setLoadingMessages(true);
    api.chat
      .getMessages(activeId)
      .then((data) => {
        if (active) {
          setMessages(data);
          setError("");
        }
      })
      .catch((err: unknown) => {
        if (active)
          setError(err instanceof Error ? err.message : "Messaggi non disponibili.");
      })
      .finally(() => {
        if (active) setLoadingMessages(false);
      });
    return () => {
      active = false;
    };
  }, [activeId]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, sending]);

  async function createSession() {
    if (creating) return;
    setCreating(true);
    setError("");
    try {
      const session = await api.chat.createSession("Nuova conversazione", scope);
      setSessions((current) => [session, ...current]);
      setActiveId(session.id);
      setMessages([]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Creazione chat non riuscita.");
    } finally {
      setCreating(false);
    }
  }

  async function deleteSession(id: string, title: string) {
    if (!window.confirm(`Eliminare la conversazione “${title}”?`)) return;
    try {
      await api.chat.deleteSession(id);
      const remaining = sessions.filter((item) => item.id !== id);
      setSessions(remaining);
      if (activeId === id) {
        setActiveId(remaining[0]?.id ?? null);
        setMessages([]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Eliminazione non riuscita.");
    }
  }

  async function sendMessage() {
    const content = input.trim();
    if (!content || !activeId || sending) return;
    const sessionId = activeId;
    const stamp = Date.now();
    const optimisticUser: ChatMessage = {
      id: `temp-${stamp}`,
      role: "user",
      content,
      citations: [],
      created_at: new Date().toISOString(),
    };
    const placeholderId = `stream-${stamp}`;
    const placeholder: ChatMessage = {
      id: placeholderId,
      role: "assistant",
      content: "",
      citations: [],
      created_at: new Date().toISOString(),
    };
    setMessages((current) => [...current, optimisticUser, placeholder]);
    setStreamingId(placeholderId);
    setInput("");
    setSending(true);
    setError("");
    if (textareaRef.current) textareaRef.current.style.height = "auto";

    let failed = false;
    try {
      await streamChatMessage(sessionId, content, {
        onDelta: (text) => {
          if (!text) return;
          setMessages((current) =>
            current.map((item) =>
              item.id === placeholderId
                ? { ...item, content: item.content + text }
                : item,
            ),
          );
        },
        onDone: (reply) => {
          setMessages((current) =>
            current.map((item) => (item.id === placeholderId ? reply : item)),
          );
          setStreamingId(null);
          setSessions((current) =>
            current.map((session) =>
              session.id === sessionId
                ? {
                    ...session,
                    title:
                      session.title === "Nuova conversazione" ||
                      session.title === "Nuova chat"
                        ? content.length > 42
                          ? `${content.slice(0, 42)}…`
                          : content
                        : session.title,
                    updated_at: reply.created_at,
                  }
                : session,
            ),
          );
        },
        onError: (message) => {
          failed = true;
          setError(message);
        },
      }, scope);
    } catch (err) {
      failed = true;
      setError(err instanceof Error ? err.message : "Invio messaggio non riuscito.");
    } finally {
      if (failed) {
        setMessages((current) =>
          current.filter(
            (item) => item.id !== placeholderId && item.id !== optimisticUser.id,
          ),
        );
        setInput(content);
      }
      setStreamingId(null);
      setSending(false);
    }
  }

  const activeSession = sessions.find((session) => session.id === activeId) ?? null;

  return (
    <div
      className={`grid h-[calc(100vh-8.5rem)] min-h-[560px] gap-5 ${
        preview
          ? "lg:grid-cols-[240px_minmax(0,1fr)_minmax(320px,0.9fr)]"
          : "lg:grid-cols-[280px_1fr]"
      }`}
    >
      {/* Sessions list */}
      <aside className="flex min-h-0 flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-card">
        <div className="border-b border-slate-200 p-4">
          <button type="button" onClick={() => void createSession()} className="btn-primary w-full" disabled={creating}>
            {creating ? <Spinner size={17} /> : <Plus size={18} />}
            Nuova chat di studio
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-2">
          {loadingSessions ? (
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
                      onClick={() => {
                        setActiveId(session.id);
                        setScopeDocumentId(session.document_id ?? "");
                      }}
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
                      onClick={() => void deleteSession(session.id, session.title)}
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

      {/* Thread */}
      <section className="flex min-h-0 flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-card">
        {error && <Alert variant="error" message={error} className="m-4" onClose={() => setError("")} />}

        {!activeSession ? (
          <div className="flex flex-1 flex-col items-center justify-center px-6 text-center">
            <span className="flex h-16 w-16 items-center justify-center rounded-2xl bg-brand-50 text-brand-600">
              <Sparkles size={28} />
            </span>
            <h3 className="mt-5 text-lg font-semibold text-slate-900">
              Inizia a studiare con i tuoi appunti
            </h3>
            <p className="mt-2 max-w-md text-sm text-slate-500">
              Crea una chat e fai una domanda: DocuSense cercherà nei tuoi appunti
              e risponderà indicando le fonti.
            </p>
            <button type="button" onClick={() => void createSession()} className="btn-primary mt-6" disabled={creating}>
              {creating ? <Spinner size={17} /> : <Plus size={18} />}
              Nuova chat di studio
            </button>
          </div>
        ) : (
          <>
            <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 px-5 py-3">
              <MessageSquareText size={18} className="shrink-0 text-brand-600" />
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-semibold text-slate-800">
                  {activeSession.title}
                </p>
                <p className="text-[11px] text-slate-400">
                  Creato il {formatDate(activeSession.created_at)}
                </p>
              </div>
              <label className="text-xs text-slate-500">
                <span className="mr-2">Cerca solo in:</span>
                <select
                  value={scopeDocumentId}
                  onChange={(event) => setScopeDocumentId(event.target.value)}
                  className="input-field max-w-[220px] py-1.5 text-xs"
                >
                  <option value="">Tutti gli appunti</option>
                  {documents.map((doc) => (
                    <option key={doc.id} value={doc.id}>
                      {doc.filename}
                    </option>
                  ))}
                </select>
              </label>
              {scopeDocumentId && (
                <button
                  type="button"
                  onClick={() =>
                    setPreview({ documentId: scopeDocumentId, page: null })
                  }
                  title="Apri anteprima con chat"
                  className="btn-ghost gap-1.5 py-1.5 text-xs"
                >
                  <Eye size={15} />
                  Anteprima
                </button>
              )}
            </div>

            <div className="flex-1 overflow-y-auto bg-slate-50/60 px-4 py-5 sm:px-6">
              {loadingMessages ? (
                <div className="flex justify-center py-12">
                  <Spinner label="Caricamento messaggi…" />
                </div>
              ) : messages.length === 0 ? (
                <div className="flex h-full flex-col items-center justify-center text-center">
                  <span className="flex h-12 w-12 items-center justify-center rounded-xl bg-white text-brand-600 shadow-sm ring-1 ring-slate-200">
                    <Sparkles size={22} />
                  </span>
                  <p className="mt-3 text-sm font-medium text-slate-700">
                    Fai una domanda ai tuoi appunti
                  </p>
                  <p className="mt-1 text-xs text-slate-500">
                    Scegli una domanda di esempio o scrivi la tua.
                  </p>
                  <div className="mt-4 flex flex-wrap justify-center gap-2">
                    {[
                      "Spiegami i concetti chiave",
                      "Fammi un riassunto per l’esame",
                      "Quali sono le formule da ricordare?",
                    ].map((suggestion) => (
                      <button
                        key={suggestion}
                        type="button"
                        onClick={() => {
                          setInput(suggestion);
                          textareaRef.current?.focus();
                        }}
                        className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-600 shadow-sm transition hover:border-brand-300 hover:text-brand-700"
                      >
                        {suggestion}
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="mx-auto max-w-3xl space-y-5">
                  {messages.map((message) =>
                    message.role === "user" ? (
                      <div key={message.id} className="flex justify-end">
                        <div className="max-w-[85%] rounded-2xl rounded-br-md bg-brand-600 px-4 py-3 text-sm leading-relaxed text-white shadow-sm">
                          <p className="whitespace-pre-wrap">{message.content}</p>
                        </div>
                      </div>
                    ) : (
                      <div key={message.id} className="flex gap-3">
                        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-white text-brand-600 shadow-sm ring-1 ring-slate-200">
                          <Sparkles size={16} />
                        </span>
                        <div className="min-w-0 flex-1">
                          <div className="rounded-2xl rounded-tl-md border border-slate-200 bg-white px-4 py-3 text-sm leading-relaxed text-slate-800 shadow-sm">
                            <p className="whitespace-pre-wrap">
                              {renderContent(
                                message.content,
                                message.citations,
                                (citation) => void openSource(citation),
                              )}
                              {message.id === streamingId && (
                                <span className="ml-0.5 inline-block h-4 w-1.5 animate-pulse bg-brand-500 align-text-bottom" />
                              )}
                            </p>
                          </div>

                          {message.citations.length > 0 && (
                            <div className="mt-3">
                              <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
                                Fonti
                              </p>
                              <div className="grid gap-2 sm:grid-cols-2">
                                {message.citations.map((citation, citationIndex) => (
                                  <button
                                    key={`${citation.chunk_id}-${citationIndex}`}
                                    type="button"
                                    title={`Apri ${citation.document_filename}`}
                                    onClick={() => void openSource(citation)}
                                    className="w-full rounded-xl border border-slate-200 bg-white p-3 text-left shadow-sm transition hover:border-brand-200 hover:bg-brand-50/40"
                                  >
                                    <div className="flex items-start gap-2">
                                      <span className="rounded-md bg-brand-50 px-1.5 py-0.5 text-[10px] font-bold text-brand-700">
                                        [{citation.marker}]
                                      </span>
                                      <FileText size={15} className="mt-0.5 shrink-0 text-brand-600" />
                                      <div className="min-w-0 flex-1">
                                        <p className="truncate text-xs font-semibold text-slate-800" title={citation.document_filename}>
                                          {citation.document_filename}
                                        </p>
                                        <p className="mt-0.5 text-[11px] text-slate-500">
                                          {locationLabel(citation)}
                                        </p>
                                      </div>
                                      <span className="rounded-md bg-emerald-50 px-1.5 py-0.5 text-[11px] font-semibold text-emerald-700">
                                        {scorePercent(citation.score)}
                                      </span>
                                    </div>
                                    <p className="mt-2 line-clamp-3 text-xs leading-relaxed text-slate-600">
                                      {citation.content}
                                    </p>
                                    {citation.support_score !== undefined && (
                                      <p
                                        className={`mt-1.5 text-[10px] font-semibold ${
                                          citation.support_score >= 0.5
                                            ? "text-emerald-600"
                                            : "text-amber-600"
                                        }`}
                                        title="Quota di termini della frase citata presenti nel brano di origine"
                                      >
                                        Supporto citazione {scorePercent(citation.support_score)}
                                      </p>
                                    )}
                                  </button>
                                ))}
                              </div>
                            </div>
                          )}

                          <div className="mt-2 flex items-center gap-2">
                            <span className="text-[11px] text-slate-400">Risposta utile?</span>
                            <button
                              type="button"
                              onClick={() => void sendFeedback(message, 1)}
                              aria-label="Risposta utile"
                              title="Risposta utile"
                              className={`rounded-lg p-1.5 transition ${
                                message.my_feedback === 1
                                  ? "bg-emerald-50 text-emerald-600"
                                  : "text-slate-400 hover:bg-slate-100 hover:text-emerald-600"
                              }`}
                            >
                              <ThumbsUp size={14} />
                            </button>
                            <button
                              type="button"
                              onClick={() => void sendFeedback(message, -1)}
                              aria-label="Risposta non utile"
                              title="Risposta non utile"
                              className={`rounded-lg p-1.5 transition ${
                                message.my_feedback === -1
                                  ? "bg-red-50 text-red-600"
                                  : "text-slate-400 hover:bg-slate-100 hover:text-red-600"
                              }`}
                            >
                              <ThumbsDown size={14} />
                            </button>
                          </div>
                        </div>
                      </div>
                    ),
                  )}
                  {sending && !streamingId && (
                    <div className="flex gap-3">
                      <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-white text-brand-600 shadow-sm ring-1 ring-slate-200">
                        <Sparkles size={16} />
                      </span>
                      <div className="rounded-2xl rounded-tl-md border border-slate-200 bg-white px-4 py-3 text-sm text-slate-500 shadow-sm">
                        <Spinner size={16} label="DocuSense sta cercando nelle fonti…" />
                      </div>
                    </div>
                  )}
                  <div ref={bottomRef} />
                </div>
              )}
            </div>

            <div className="border-t border-slate-200 bg-white p-4">
              <div className="flex items-end gap-2">
                <textarea
                  ref={textareaRef}
                  value={input}
                  rows={1}
                  placeholder="Chiedi una spiegazione… (Invio per inviare, Shift+Invio per andare a capo)"
                  onChange={(event) => setInput(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" && !event.shiftKey) {
                      event.preventDefault();
                      void sendMessage();
                    }
                  }}
                  disabled={sending}
                  className="input-field max-h-40 min-h-[44px] flex-1 resize-none py-3"
                />
                <button
                  type="button"
                  onClick={() => void sendMessage()}
                  disabled={sending || !input.trim()}
                  aria-label="Invia messaggio"
                  className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-brand-600 text-white transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {sending ? <Spinner size={18} /> : <Send size={18} />}
                </button>
              </div>
              <p className="mt-2 flex items-center gap-1 text-[11px] text-slate-400">
                <ArrowUp size={12} />
                Clicca una citazione per aprire l’appunto. Verifica sempre le fonti.
              </p>
            </div>
          </>
        )}
      </section>

      {preview && (
        <aside className="hidden min-h-0 lg:block">
          <DocumentChatPanel
            documentId={preview.documentId}
            initialPage={preview.page}
            layout="stack"
            onClose={() => setPreview(null)}
          />
        </aside>
      )}
    </div>
  );
}
