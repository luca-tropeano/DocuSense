"use client";

import type { Document } from "@/lib/types";

type Props = {
  documents: Document[];
  selected: string[];
  onChange: (ids: string[]) => void;
  onlyExcel?: boolean;
  max?: number;
};

export default function DocumentPicker({
  documents,
  selected,
  onChange,
  onlyExcel = false,
  max,
}: Props) {
  const available = documents.filter(
    (doc) => doc.status === "ready" && (!onlyExcel || doc.file_type === "xlsx"),
  );
  if (!available.length) {
    return <p className="text-sm text-slate-500">Nessun documento idoneo disponibile.</p>;
  }
  return (
    <div className="grid gap-2 sm:grid-cols-2">
      {available.map((doc) => {
        const checked = selected.includes(doc.id);
        return (
          <label
            key={doc.id}
            className={`flex cursor-pointer items-start gap-2 rounded-xl border px-3 py-2.5 text-sm transition ${
              checked ? "border-brand-400 bg-brand-50" : "border-slate-200 hover:bg-slate-50"
            }`}
          >
            <input
              type="checkbox"
              checked={checked}
              onChange={() => {
                if (checked) onChange(selected.filter((id) => id !== doc.id));
                else if (!max || selected.length < max) onChange([...selected, doc.id]);
              }}
              className="mt-1 accent-brand-600"
            />
            <span className="min-w-0">
              <span className="block truncate font-medium text-slate-800">
                {doc.filename}
              </span>
              <span className="text-xs text-slate-500">
                v{doc.version} · {doc.chunk_count} brani
              </span>
            </span>
          </label>
        );
      })}
    </div>
  );
}
