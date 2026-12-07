"use client";

import { Eye, MessageSquareText, Plus, Sparkles } from "lucide-react";
import Alert from "@/components/Alert";
import DocumentChatPanel from "@/components/DocumentChatPanel";
import Spinner from "@/components/Spinner";
import { formatDate } from "@/lib/format";
import ChatComposer from "./_components/ChatComposer";
import MessageThread from "./_components/MessageThread";
import SessionList from "./_components/SessionList";
import { useChat } from "./_hooks/useChat";

export default function ChatPage() {
  const chat = useChat();

  return (
    <div
      className={`grid h-[calc(100vh-8.5rem)] min-h-[560px] gap-5 ${
        chat.preview
          ? "lg:grid-cols-[240px_minmax(0,1fr)_minmax(320px,0.9fr)]"
          : "lg:grid-cols-[280px_1fr]"
      }`}
    >
      <SessionList
        sessions={chat.sessions}
        activeId={chat.activeId}
        loading={chat.loadingSessions}
        creating={chat.creating}
        onCreate={() => void chat.createSession()}
        onSelect={chat.selectSession}
        onDelete={(id, title) => void chat.deleteSession(id, title)}
      />

      <section className="flex min-h-0 flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-card">
        {chat.error && (
          <Alert
            variant="error"
            message={chat.error}
            className="m-4"
            onClose={() => chat.setError("")}
          />
        )}

        {!chat.activeSession ? (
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
            <button
              type="button"
              onClick={() => void chat.createSession()}
              className="btn-primary mt-6"
              disabled={chat.creating}
            >
              {chat.creating ? <Spinner size={17} /> : <Plus size={18} />}
              Nuova chat di studio
            </button>
          </div>
        ) : (
          <>
            <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 px-5 py-3">
              <MessageSquareText size={18} className="shrink-0 text-brand-600" />
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-semibold text-slate-800">
                  {chat.activeSession.title}
                </p>
                <p className="text-[11px] text-slate-400">
                  Creato il {formatDate(chat.activeSession.created_at)}
                </p>
              </div>
              <label className="text-xs text-slate-500">
                <span className="mr-2">Cerca solo in:</span>
                <select
                  value={chat.scopeDocumentId}
                  onChange={(event) => chat.setScopeDocumentId(event.target.value)}
                  className="input-field max-w-[220px] py-1.5 text-xs"
                >
                  <option value="">Tutti gli appunti</option>
                  {chat.documents.map((doc) => (
                    <option key={doc.id} value={doc.id}>
                      {doc.filename}
                    </option>
                  ))}
                </select>
              </label>
              {chat.scopeDocumentId && (
                <button
                  type="button"
                  onClick={() =>
                    chat.setPreview({ documentId: chat.scopeDocumentId, page: null })
                  }
                  title="Apri anteprima con chat"
                  className="btn-ghost gap-1.5 py-1.5 text-xs"
                >
                  <Eye size={15} />
                  Anteprima
                </button>
              )}
            </div>

            <MessageThread
              messages={chat.messages}
              loading={chat.loadingMessages}
              sending={chat.sending}
              streamingId={chat.streamingId}
              bottomRef={chat.bottomRef}
              onOpenSource={chat.openSource}
              onFeedback={(message, rating) => void chat.sendFeedback(message, rating)}
              onSuggestion={chat.chooseSuggestion}
            />

            <ChatComposer
              input={chat.input}
              onInputChange={chat.setInput}
              sending={chat.sending}
              textareaRef={chat.textareaRef}
              onSend={() => void chat.sendMessage()}
            />
          </>
        )}
      </section>

      {chat.preview && (
        <aside className="hidden min-h-0 lg:block">
          <DocumentChatPanel
            documentId={chat.preview.documentId}
            initialPage={chat.preview.page}
            layout="stack"
            onClose={() => chat.setPreview(null)}
          />
        </aside>
      )}
    </div>
  );
}
