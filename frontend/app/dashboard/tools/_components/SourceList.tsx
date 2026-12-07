"use client";

import type { SourceRef } from "@/lib/types";

export default function SourceList({ sources }: { sources: SourceRef[] }) {
  if (!sources.length) return null;
  return (
    <div className="mt-4">
      <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
        Fonti
      </p>
      <div className="space-y-2">
        {sources.map((source, index) => (
          <div
            key={`${source.document_id}-${index}`}
            className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2"
          >
            <p className="text-xs font-semibold text-slate-700">
              {source.document_filename} · {source.location}
            </p>
            <p className="mt-1 line-clamp-2 text-xs text-slate-500">{source.content}</p>
          </div>
        ))}
      </div>
    </div>
  );
}
