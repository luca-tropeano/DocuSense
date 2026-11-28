"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Download, ExternalLink, Send, Sparkles, X } from "lucide-react";
import Alert from "@/components/Alert";
import Spinner from "@/components/Spinner";
import { api, streamChatMessage } from "@/lib/api";
import { formatDate, locationLabel, scorePercent } from "@/lib/format";
import type {
  AppConfig,
  ChatMessage,
  ChatSession,
  DocumentPreview,
} from "@/lib/types";

interface Props {
  documentId: string;
  onClose: () => void;
  initialPage?: number | null;
  layout?: "split" | "stack";
}

export default function DocumentChatPanel({
  documentId,
  onClose,
  initialPage = null,
  layout = "split",
}: Props) {
  const [preview, setPreview] = useState<DocumentPreview | null>(null);
  const [session, setSession] = useState<ChatSession | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [loading, setLoading] = useState(true);
  const [rendering, setRendering] = useState(true);
  const [renderUrl, setRenderUrl] = useState<string | null>(null);
  const [renderFormat, setRenderFormat] = useState<"pdf" | "text">("pdf");
  const [renderText, setRenderText] = useState("");
  const [appConfig, setAppConfig] = useState<AppConfig | null>(null);
  const [previewUnavailable, setPreviewUnavailable] = useState(false);
  const [sending, setSending] = useState(false);
  const [input, setInput] = useState("");
  const [error, setError] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);
  const pageRefs = useRef<Record<number, HTMLDivElement | null>>({});

  useEffect(() => {
    let active = true;
    setLoading(true);
    setRendering(true);
    setError("");
    setRenderUrl(null);
    setRenderText("");
    setPreviewUnavailable(false);
    (async () => {
      try {
        const [data, sessions, config] = await Promise.all([
          api.documents.preview(documentId),
          api.chat.listSessions(),
          api.config.get(),
        ]);
        if (!active) return;
        setPreview(data);
        setAppConfig(config);
        if (!config.preview_enabled) {
          // In anon il backend non espone originali: vengono mostrati solo i
          // chunk già sanificati restituiti dall'endpoint di preview.
          setRenderFormat("text");
          setRenderText(
            data.chunks.map((chunk) => chunk.content).join("\n\n") ||
              "Testo anonimizzato non disponibile.",
          );
        } else {
          try {
            if (data.file_type === "txt") {
              setRenderFormat("text");
              const rendered = await api.documents.render(documentId);
              if (active) setRenderText(await rendered.blob.text());
            } else {
              // URL diretta: il visualizzatore PDF nativo del browser gestisce
              // pagine, zoom e selezione testo molto meglio di un blob URL.
              setRenderFormat("pdf");
              setRenderUrl(api.documents.renderUrl(documentId));
            }
          } catch {
            if (active) setPreviewUnavailable(true);
          }
        }
        if (!active) return;
        const existing = sessions.find((item) => item.document_id === documentId);
        const chat =
          existing ??
          (await api.chat.createSession(`Chat · ${data.filename}`, {
            document_id: documentId,
          }));
        if (!active) return;
        setSession(chat);
        setMessages(await api.chat.getMessages(chat.id));
      } catch (err) {
        if (active)
          setError(err instanceof Error ? err.message : "Anteprima non disponibile.");
      } finally {
        if (active) {
          setLoading(false);
          setRendering(false);
        }
      }
    })();
    return () => {
      active = false;
    };
  }, [documentId]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, sending]);

  useEffect(() => {
    if (initialPage && pageRefs.current[initialPage]) {
      pageRefs.current[initialPage]?.scrollIntoView({
        behavior: "smooth",
        block: "center",
      });
    }
  }, [initialPage, preview]);

  const send = useCallback(async () => {
    const content = input.trim();
    if (!content || !session || sending) return;
    const placeholderId = `preview-${Date.now()}`;
    const stamp = new Date().toISOString();
    setMessages((current) => [
      ...current,
      { id: `preview-user-${stamp}`, role: "user", content, citations: [], created_at: stamp },
      { id: placeholderId, role: "assistant", content: "", citations: [], created_at: stamp },
    ]);
    setInput("");
    setSending(true);
    setError("");
    let failed = false;
    try {
      await streamChatMessage(
        session.id,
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
          },
          onError: (message) => {
            failed = true;
            setError(message);
          },
        },
        { document_id: documentId },
      );
    } catch (err) {
      failed = true;
      setError(err instanceof Error ? err.message : "Invio non riuscito.");
    } finally {
      if (failed) {
        setMessages((current) =>
          current.filter(
            (item) =>
              item.id !== placeholderId &&
              !item.id.startsWith(`preview-user-${stamp}`),
          ),
        );
        setInput(content);
      }
      setSending(false);
    }
  }, [documentId, input, sending, session]);

  function openInNewTab() {
    if (!renderUrl) return;
    const target = `${renderUrl}${initialPage ? `#page=${initialPage}` : ""}`;
    window.open(target, "_blank", "noopener,noreferrer");
  }

  async function downloadOriginal() {
    try {
      const blob = await api.documents.openFile(documentId);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = preview?.filename ?? "documento";
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Download non riuscito.");
    }
  }

  const previewPane = (
    <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
      <div className="flex items-center justify-between gap-2 border-b border-slate-200 px-4 py-3">
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold text-slate-800">
            {preview?.filename ?? "Anteprima"}
          </p>
          <p className="text-[11px] text-slate-400">
            {appConfig && !appConfig.preview_enabled
              ? "Testo anonimizzato"
              : previewUnavailable
                ? "Anteprima non disponibile"
                : renderFormat === "pdf"
                  ? "Documento renderizzato"
                  : "Testo originale"}
            {preview?.page_count ? ` · ${preview.page_count} pagine` : ""}
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-1">
          {!previewUnavailable && renderFormat === "pdf" && renderUrl && (
            <button
              type="button"
              onClick={openInNewTab}
              title="Apri il documento in una nuova scheda"
              aria-label="Apri il documento in una nuova scheda"
              className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-brand-700"
            >
              <ExternalLink size={17} />
            </button>
          )}
          {appConfig?.preview_enabled !== false && !previewUnavailable && (
            <button
              type="button"
              onClick={() => void downloadOriginal()}
              title="Scarica il file originale"
              aria-label="Scarica il file originale"
              className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-brand-700"
            >
              <Download size={17} />
            </button>
          )}
          <button
            type="button"
            onClick={onClose}
            aria-label="Chiudi anteprima"
            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
          >
            <X size={17} />
          </button>
        </div>
      </div>

      {(loading || rendering) && (
        <div className="flex flex-1 items-center justify-center bg-slate-50">
          <Spinner label={rendering ? "Preparazione dell'anteprima…" : "Caricamento…"} />
        </div>
      )}

      {!loading && !rendering && preview?.summary && (
        <div className="border-b border-brand-100 bg-brand-50/60 px-4 py-2">
          <p className="line-clamp-2 text-xs text-slate-700">
            <span className="font-semibold text-brand-700">
              {preview.summary_focus ? "Riassunto mirato: " : "Riassunto: "}
            </span>
            {preview.summary}
          </p>
        </div>
      )}

      {!loading && !rendering && !previewUnavailable && renderFormat === "pdf" && (
        <div className="min-h-0 flex-1 overflow-auto bg-slate-200/70 p-3 sm:p-5">
          <div className="mx-auto flex max-w-4xl flex-col items-center gap-5">
            {Array.from(
              { length: Math.min(preview?.page_count || 1, 200) },
              (_, index) => index + 1,
            ).map((page) => (
              <div
                key={page}
                ref={(element) => {
                  pageRefs.current[page] = element;
                }}
                className="w-full rounded-lg bg-white p-2 shadow-sm"
              >
                <p className="mb-2 text-center text-[11px] font-medium text-slate-500">
                  Pagina {page}
                </p>
                {/* eslint-disable-next-line @next/next/no-img-element -- pagine PDF renderizzate dal backend, dimensioni dinamiche */}
                <img
                  src={api.documents.pageUrl(documentId, page)}
                  alt={`Pagina ${page} di ${preview?.filename ?? "documento"}`}
                  loading="lazy"
                  className="mx-auto w-full rounded border border-slate-200"
                />
              </div>
            ))}
          </div>
        </div>
      )}

      {!loading && !rendering && previewUnavailable && (
        <div className="flex-1 bg-slate-50 p-4 text-xs text-slate-500">
          Anteprima visiva non disponibile. Puoi comunque usare la chat e la ricerca.
        </div>
      )}

      {!loading && !rendering && renderFormat === "text" && !previewUnavailable && (
        <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
          {appConfig && !appConfig.preview_enabled && (
            <p className="border-b border-brand-100 bg-brand-50/60 px-4 py-2 text-[11px] text-brand-800">
              Modalità anonima: vedi solo il testo sanificato indicizzato.
            </p>
          )}
          <pre className="min-h-0 flex-1 overflow-auto whitespace-pre-wrap bg-white p-4 text-xs leading-relaxed text-slate-700">
            {renderText}
          </pre>
        </div>
      )}
    </div>
  );

  const chatPane = (
    <div className="flex min-h-0 flex-1 flex-col border-t border-slate-200 bg-white lg:border-l lg:border-t-0">
      <div className="flex items-center gap-2 border-b border-slate-200 px-4 py-3">
        <Sparkles size={16} className="text-brand-600" />
        <div className="min-w-0">
          <p className="text-sm font-semibold text-slate-800">Chiedi a questo file</p>
          <p className="text-[11px] text-slate-400">
            Le risposte usano solo questo documento
          </p>
        </div>
      </div>
      <div className="min-h-0 flex-1 space-y-3 overflow-y-auto bg-slate-50/40 p-4">
        {messages.length === 0 && !loading ? (
          <p className="py-6 text-center text-sm text-slate-500">
            Domanda esempio: “Quali sono i punti principali di questo file?”
          </p>
        ) : null}
        {messages.map((message) =>
          message.role === "user" ? (
            <div key={message.id} className="flex justify-end">
              <div className="max-w-[90%] rounded-2xl rounded-br-md bg-brand-600 px-3 py-2 text-xs leading-relaxed text-white">
                {message.content}
              </div>
            </div>
          ) : (
            <div key={message.id} className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
              <p className="whitespace-pre-wrap text-xs leading-relaxed text-slate-800">
                {message.content}
              </p>
              {message.citations.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {message.citations.map((citation, index) => (
                    <span
                      key={`${citation.chunk_id}-${index}`}
                      className="rounded-md bg-brand-50 px-1.5 py-0.5 text-[10px] font-semibold text-brand-700"
                      title={`${locationLabel(citation)} · ${scorePercent(citation.score)}`}
                    >
                      [{citation.marker}] {citation.document_filename}
                    </span>
                  ))}
                </div>
              )}
              <p className="mt-2 text-[10px] text-slate-400">
                {formatDate(message.created_at)}
              </p>
            </div>
          ),
        )}
        {sending && (
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <Spinner size={14} /> DocuSense sta rispondendo…
          </div>
        )}
        <div ref={bottomRef} />
      </div>
      <div className="border-t border-slate-200 p-3">
        <div className="flex items-end gap-2">
          <textarea
            value={input}
            rows={1}
            onChange={(event) => setInput(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                void send();
              }
            }}
            placeholder="Scrivi una domanda sul documento…"
            disabled={sending || !session}
            className="input-field max-h-32 min-h-[40px] flex-1 resize-none py-2 text-sm"
          />
          <button
            type="button"
            onClick={() => void send()}
            disabled={sending || !input.trim() || !session}
            aria-label="Invia domanda"
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-brand-600 text-white transition hover:bg-brand-700 disabled:opacity-50"
          >
            {sending ? <Spinner size={16} /> : <Send size={16} />}
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex h-full min-h-0 flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-card">
      {error && (
        <Alert variant="error" message={error} className="m-3" onClose={() => setError("")} />
      )}
      <div
        className={
          layout === "split"
            ? "grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-2"
            : "flex min-h-0 flex-1 flex-col"
        }
      >
        {previewPane}
        {chatPane}
      </div>
    </div>
  );
}
