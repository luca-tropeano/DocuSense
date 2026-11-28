"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { FileSearch, Filter, Search, Sparkles } from "lucide-react";
import Alert from "@/components/Alert";
import Spinner from "@/components/Spinner";
import { api } from "@/lib/api";
import { locationLabel, scorePercent } from "@/lib/format";
import type { Document, SearchFacets, SearchResult } from "@/lib/types";

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function highlight(text: string, query: string): React.ReactNode {
  const terms = query
    .trim()
    .split(/\s+/)
    .filter((term) => term.length > 1)
    .map(escapeRegExp);
  if (terms.length === 0) return text;
  const regex = new RegExp(`(${terms.join("|")})`, "gi");
  return text
    .split(regex)
    .map((part, index) =>
      index % 2 === 1 ? (
        <mark key={index} className="rounded bg-amber-100 px-0.5 text-amber-900">
          {part}
        </mark>
      ) : (
        <span key={index}>{part}</span>
      ),
    );
}

export default function SearchPage() {
  const router = useRouter();
  const [documents, setDocuments] = useState<Document[]>([]);
  const [query, setQuery] = useState("");
  const [documentId, setDocumentId] = useState("");
  const [mode, setMode] = useState<"vector" | "hybrid" | "rerank">("vector");
  const [results, setResults] = useState<SearchResult[]>([]);
  const [searching, setSearching] = useState(false);
  const [searched, setSearched] = useState(false);
  const [error, setError] = useState("");
  const [docsError, setDocsError] = useState("");
  const [projectId, setProjectId] = useState("");
  const [selectedTags, setSelectedTags] = useState<string[]>([]);
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [facets, setFacets] = useState<SearchFacets | null>(null);

  useEffect(() => {
    api.documents
      .list()
      .then((data) => setDocuments(data.filter((doc) => doc.status === "ready")))
      .catch((err: unknown) =>
        setDocsError(
          err instanceof Error
            ? err.message
            : "Impossibile caricare l'elenco documenti.",
        ),
      );
  }, []);

  useEffect(() => {
    api.search
      .facets()
      .then(setFacets)
      .catch(() => undefined);
  }, []);

  const projects = Array.from(
    new Map(
      documents
        .filter((doc) => doc.project_id && doc.project_name)
        .map((doc) => [doc.project_id as string, doc.project_name as string]),
    ).entries(),
  );
  const availableTags = Array.from(
    new Set([
      ...Object.keys(facets?.by_tag ?? {}),
      ...documents.flatMap((doc) => doc.tags ?? []),
    ]),
  ).slice(0, 24);

  async function runSearch(event?: React.FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    if (!query.trim()) {
      setError("Inserisci un termine o una domanda da cercare.");
      return;
    }
    setSearching(true);
    setError("");
    setSearched(true);
    try {
      const data = await api.search.query(
        query.trim(),
        20,
        documentId || null,
        mode,
        {
          document_id: documentId || null,
          project_id: projectId || null,
          tags: selectedTags,
          date_from: dateFrom || null,
          date_to: dateTo || null,
        },
      );
      setResults(data);
      void api.search
        .facets({
          document_id: documentId || null,
          project_id: projectId || null,
          tags: selectedTags,
          date_from: dateFrom || null,
          date_to: dateTo || null,
        })
        .then(setFacets)
        .catch(() => undefined);
    } catch (err) {
      setResults([]);
      setError(err instanceof Error ? err.message : "Ricerca non riuscita.");
    } finally {
      setSearching(false);
    }
  }

  function scoreWidth(score: number): number {
    const normalized = score > 1 ? score / 100 : score;
    return Math.max(2, Math.min(100, Math.round(normalized * 100)));
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold tracking-tight text-slate-900">
          Cerca negli appunti
        </h2>
        <p className="mt-1 text-sm text-slate-500">
          Trova i passaggi più rilevanti nei tuoi materiali di studio, anche se non usi le
          parole esatte.
        </p>
      </div>

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
        <form onSubmit={(event) => void runSearch(event)} className="space-y-4">
          {error && (
            <Alert variant="error" message={error} onClose={() => setError("")} />
          )}
          {docsError && <Alert variant="error" message={docsError} />}

          <div className="flex flex-col gap-3 sm:flex-row">
            <div className="relative flex-1">
              <Search
                size={19}
                className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-slate-400"
              />
              <input
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Cerca negli appunti…"
                aria-label="Query di ricerca"
                className="input-field py-3 pl-11"
              />
            </div>
            <button type="submit" className="btn-primary px-6" disabled={searching}>
              {searching ? <Spinner size={18} label="Ricerca…" /> : <><Search size={18} /> Cerca</>}
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-medium text-slate-500">Modalità</span>
            <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-1">
              <button
                type="button"
                onClick={() => setMode("vector")}
                className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                  mode === "vector" ? "bg-white text-brand-700 shadow-sm" : "text-slate-500"
                }`}
              >
                Semantica
              </button>
              <button
                type="button"
                onClick={() => setMode("hybrid")}
                className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                  mode === "hybrid" ? "bg-white text-brand-700 shadow-sm" : "text-slate-500"
                }`}
              >
                Ibrida
              </button>
              <button
                type="button"
                onClick={() => setMode("rerank")}
                className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                  mode === "rerank" ? "bg-white text-brand-700 shadow-sm" : "text-slate-500"
                }`}
              >
                Reranking
              </button>
            </div>
            <Filter size={16} className="ml-2 text-slate-400" />
            <label htmlFor="document-filter" className="text-xs font-medium text-slate-500">
              Filtra per appunto
            </label>
            <select
              id="document-filter"
              value={documentId}
              onChange={(event) => setDocumentId(event.target.value)}
              className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-700 outline-none transition focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
            >
              <option value="">Tutti gli appunti</option>
              {documents.map((doc) => (
                <option key={doc.id} value={doc.id}>
                  {doc.filename}
                </option>
              ))}
            </select>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <label className="text-xs font-medium text-slate-500">
              Materia
              <select
                value={projectId}
                onChange={(event) => setProjectId(event.target.value)}
                className="input-field mt-1 py-2 text-xs"
              >
                <option value="">Tutti i progetti</option>
                {projects.map(([id, name]) => (
                  <option key={id} value={id}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
            <label className="text-xs font-medium text-slate-500">
              Creato dal
              <input
                type="date"
                value={dateFrom}
                onChange={(event) => setDateFrom(event.target.value)}
                className="input-field mt-1 py-2 text-xs"
              />
            </label>
            <label className="text-xs font-medium text-slate-500">
              Creato fino al
              <input
                type="date"
                value={dateTo}
                onChange={(event) => setDateTo(event.target.value)}
                className="input-field mt-1 py-2 text-xs"
              />
            </label>
          </div>

          {availableTags.length > 0 && (
            <div>
              <p className="mb-2 text-xs font-medium text-slate-500">
                Tag {selectedTags.length > 0 && `· ${selectedTags.length} selezionati`}
              </p>
              <div className="flex flex-wrap gap-2">
                {availableTags.map((tag) => {
                  const active = selectedTags.includes(tag);
                  return (
                    <button
                      key={tag}
                      type="button"
                      onClick={() =>
                        setSelectedTags((current) =>
                          active
                            ? current.filter((item) => item !== tag)
                            : [...current, tag],
                        )
                      }
                      className={`rounded-full border px-2.5 py-1 text-xs font-medium transition ${
                        active
                          ? "border-brand-500 bg-brand-600 text-white"
                          : "border-slate-200 bg-white text-slate-600 hover:border-brand-300 hover:text-brand-700"
                      }`}
                    >
                      {tag}
                      {facets?.by_tag[tag] ? (
                        <span className={active ? "ml-1 text-brand-100" : "ml-1 text-slate-400"}>
                          {facets.by_tag[tag]}
                        </span>
                      ) : null}
                    </button>
                  );
                })}
              </div>
            </div>
          )}
        </form>
      </section>

      {searching && (
        <div className="flex items-center justify-center rounded-2xl border border-slate-200 bg-white py-16 shadow-card">
          <Spinner label="Ricerca dei passaggi rilevanti…" />
        </div>
      )}

      {!searching && !searched && (
        <div className="flex flex-col items-center rounded-2xl border border-slate-200 bg-white px-6 py-16 text-center shadow-card">
          <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-brand-50 text-brand-600">
            <FileSearch size={26} />
          </span>
          <h3 className="mt-4 text-base font-semibold text-slate-800">
            Pronto per la ricerca
          </h3>
          <p className="mt-1 max-w-md text-sm text-slate-500">
            Scrivi un termine o una frase e premi “Cerca”. I risultati mostreranno
            il documento, la posizione e il grado di somiglianza.
          </p>
        </div>
      )}

      {!searching && searched && !error && results.length === 0 && (
        <div className="flex flex-col items-center rounded-2xl border border-slate-200 bg-white px-6 py-16 text-center shadow-card">
          <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-slate-100 text-slate-400">
            <Sparkles size={26} />
          </span>
          <h3 className="mt-4 text-base font-semibold text-slate-800">
            Nessun risultato trovato
          </h3>
          <p className="mt-1 max-w-md text-sm text-slate-500">
            Prova con parole diverse, rimuovi il filtro sul documento o verifica
            che l&apos;indicizzazione sia completata.
          </p>
        </div>
      )}

      {!searching && results.length > 0 && (
        <section className="space-y-3">
          <p className="text-sm text-slate-500">
            {results.length} {results.length === 1 ? "risultato" : "risultati"} per “
            <span className="font-medium text-slate-700">{query}</span>”
          </p>
          {results.map((result) => (
            <article
              key={result.chunk_id}
              className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card transition hover:border-brand-200"
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <h3 className="truncate text-sm font-semibold text-slate-900" title={result.document_filename}>
                    {result.document_filename}
                  </h3>
                  <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                    <span className="inline-flex rounded-md bg-brand-50 px-2 py-1 text-[11px] font-medium text-brand-700">
                      {locationLabel(result)}
                    </span>
                    {result.project_name && (
                      <span className="rounded-md bg-slate-100 px-2 py-1 text-[11px] font-medium text-slate-600">
                        {result.project_name}
                      </span>
                    )}
                    {(result.tags ?? []).slice(0, 3).map((tag) => (
                      <span
                        key={tag}
                        className="rounded-md bg-emerald-50 px-2 py-1 text-[11px] font-medium text-emerald-700"
                      >
                        {tag}
                      </span>
                    ))}
                    <button
                      type="button"
                      onClick={() =>
                        router.push(`/dashboard/chat?document_id=${result.document_id}`)
                      }
                      className="rounded-md px-2 py-1 text-[11px] font-semibold text-brand-700 hover:bg-brand-50"
                      title="Apri una chat limitata a questo documento"
                    >
                      Chiedi al file →
                    </button>
                  </div>
                </div>
                <div className="w-32 shrink-0">
                  <div className="mb-1 flex items-center justify-between text-[11px] text-slate-500">
                    <span>Rilevanza</span>
                    <span className="font-semibold text-slate-700">
                      {scorePercent(result.score)}
                    </span>
                  </div>
                  <div className="h-1.5 overflow-hidden rounded-full bg-slate-100">
                    <div
                      className="h-full rounded-full bg-brand-500"
                      style={{ width: `${scoreWidth(result.score)}%` }}
                    />
                  </div>
                  {mode !== "vector" && (
                    <p className="mt-1 text-[10px] text-slate-400">
                      Vettoriale {scorePercent(result.vector_score ?? 0)} · Testo{" "}
                      {scorePercent(result.text_score ?? 0)}
                    </p>
                  )}
                </div>
              </div>
              <p className="mt-3 whitespace-pre-wrap text-sm leading-relaxed text-slate-700">
                {highlight(result.content, query)}
              </p>
            </article>
          ))}
        </section>
      )}
    </div>
  );
}
