"use client";

import { ArrowUp, Send } from "lucide-react";
import Spinner from "@/components/Spinner";

type Props = {
  input: string;
  onInputChange: (value: string) => void;
  sending: boolean;
  textareaRef: React.RefObject<HTMLTextAreaElement | null>;
  onSend: () => void;
};

export default function ChatComposer({
  input,
  onInputChange,
  sending,
  textareaRef,
  onSend,
}: Props) {
  return (
    <div className="border-t border-slate-200 bg-white p-4">
      <div className="flex items-end gap-2">
        <textarea
          ref={textareaRef}
          value={input}
          rows={1}
          placeholder="Chiedi una spiegazione… (Invio per inviare, Shift+Invio per andare a capo)"
          onChange={(event) => onInputChange(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey) {
              event.preventDefault();
              onSend();
            }
          }}
          disabled={sending}
          className="input-field max-h-40 min-h-[44px] flex-1 resize-none py-3"
        />
        <button
          type="button"
          onClick={onSend}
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
  );
}
