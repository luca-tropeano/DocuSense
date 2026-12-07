"use client";

import { FileText, Sparkles, ThumbsDown, ThumbsUp } from "lucide-react";
import Spinner from "@/components/Spinner";
import { locationLabel, scorePercent } from "@/lib/format";
import type { ChatMessage, Citation } from "@/lib/types";

const SUGGESTIONS = [
  "Spiegami i concetti chiave",
  "Fammi un riassunto per l’esame",
  "Quali sono le formule da ricordare?",
];

export function renderContent(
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

type Props = {
  messages: ChatMessage[];
  loading: boolean;
  sending: boolean;
  streamingId: string | null;
  bottomRef: React.RefObject<HTMLDivElement | null>;
  onOpenSource: (citation: Citation) => void;
  onFeedback: (message: ChatMessage, rating: -1 | 1) => void;
  onSuggestion: (suggestion: string) => void;
};

export default function MessageThread({
  messages,
  loading,
  sending,
  streamingId,
  bottomRef,
  onOpenSource,
  onFeedback,
  onSuggestion,
}: Props) {
  return (
    <div className="flex-1 overflow-y-auto bg-slate-50/60 px-4 py-5 sm:px-6">
      {loading ? (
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
            {SUGGESTIONS.map((suggestion) => (
              <button
                key={suggestion}
                type="button"
                onClick={() => onSuggestion(suggestion)}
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
                      {renderContent(message.content, message.citations, onOpenSource)}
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
                            onClick={() => onOpenSource(citation)}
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
                      onClick={() => onFeedback(message, 1)}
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
                      onClick={() => onFeedback(message, -1)}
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
  );
}
