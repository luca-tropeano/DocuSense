"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, streamChatMessage } from "@/lib/api";
import type { ChatMessage, ChatSession, ChatScope, Citation, Document } from "@/lib/types";

export type ChatPreview = {
  documentId: string;
  page: number | null;
};

export function useChat() {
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
  const [preview, setPreview] = useState<ChatPreview | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const scope: ChatScope | undefined = scopeDocumentId
    ? {
        document_id: scopeDocumentId,
        tags: documents.find((item) => item.id === scopeDocumentId)?.tags ?? [],
      }
    : undefined;

  const activeSession = sessions.find((session) => session.id === activeId) ?? null;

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
      setError(err instanceof Error ? err.message : "Feedback non salvato.");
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
      await streamChatMessage(
        sessionId,
        content,
        {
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
        },
        scope,
      );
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

  function selectSession(session: ChatSession) {
    setActiveId(session.id);
    setScopeDocumentId(session.document_id ?? "");
  }

  function chooseSuggestion(suggestion: string) {
    setInput(suggestion);
    textareaRef.current?.focus();
  }

  return {
    sessions,
    activeId,
    messages,
    loadingSessions,
    loadingMessages,
    sending,
    streamingId,
    creating,
    error,
    setError,
    input,
    setInput,
    documents,
    scopeDocumentId,
    setScopeDocumentId,
    preview,
    setPreview,
    bottomRef,
    textareaRef,
    scope,
    activeSession,
    openSource,
    sendFeedback,
    loadSessions,
    createSession,
    deleteSession,
    sendMessage,
    selectSession,
    chooseSuggestion,
  };
}
