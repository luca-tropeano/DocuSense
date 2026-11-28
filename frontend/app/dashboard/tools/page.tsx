"use client";

import { useEffect, useState } from "react";
import {
  Braces,
  Download,
  GitCompareArrows,
  ListChecks,
  Play,
  ShieldAlert,
  Table2,
} from "lucide-react";
import Alert from "@/components/Alert";
import Spinner from "@/components/Spinner";
import { api } from "@/lib/api";
import type {
  CompareResult,
  Document,
  ExcelResult,
  ExtractResult,
  QuizCheck,
  QuizItem,
  SecurityFinding,
  SourceRef,
} from "@/lib/types";

type Tab = "compare" | "quiz" | "extract" | "excel" | "security";

const tabs: { id: Tab; label: string; icon: typeof Braces }[] = [
  { id: "compare", label: "Confronta appunti", icon: GitCompareArrows },
  { id: "quiz", label: "Quiz e flashcard", icon: ListChecks },
  { id: "extract", label: "Estrai dati e formule", icon: Braces },
  { id: "excel", label: "Tabelle Excel", icon: Table2 },
  { id: "security", label: "Controllo dati sensibili", icon: ShieldAlert },
];

function downloadFile(content: string, filename: string, mime: string) {
  const url = URL.createObjectURL(new Blob(["\ufeff", content], { type: mime }));
  const link = window.document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function escapeHtml(value: unknown): string {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function toExcelHtml(data: Record<string, unknown>): string {
  const rows: Record<string, unknown>[] = Array.isArray(data.items)
    ? (data.items as Record<string, unknown>[])
    : Array.isArray(data.requirements)
      ? (data.requirements as Record<string, unknown>[])
      : [data];
  const headers: string[] = [];
  for (const row of rows) {
    for (const key of Object.keys(row)) if (!headers.includes(key)) headers.push(key);
  }
  const body = rows
    .map(
      (row) =>
        `<tr>${headers
          .map((key) => `<td>${escapeHtml(row[key])}</td>`)
          .join("")}</tr>`,
    )
    .join("");
  return `<table><thead><tr>${headers
    .map((key) => `<th>${escapeHtml(key)}</th>`)
    .join("")}</tr></thead><tbody>${body}</tbody></table>`;
}

function SourceList({ sources }: { sources: SourceRef[] }) {
  if (!sources.length) return null;
  return (
    <div className="mt-4">
      <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Fonti</p>
      <div className="space-y-2">
        {sources.map((source, index) => (
          <div key={`${source.document_id}-${index}`} className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2">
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

function DocumentPicker({
  documents,
  selected,
  onChange,
  onlyExcel = false,
  max,
}: {
  documents: Document[];
  selected: string[];
  onChange: (ids: string[]) => void;
  onlyExcel?: boolean;
  max?: number;
}) {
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
              <span className="block truncate font-medium text-slate-800">{doc.filename}</span>
              <span className="text-xs text-slate-500">v{doc.version} · {doc.chunk_count} brani</span>
            </span>
          </label>
        );
      })}
    </div>
  );
}

export default function ToolsPage() {
  const [tab, setTab] = useState<Tab>("compare");
  const [documents, setDocuments] = useState<Document[]>([]);
  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [quizIds, setQuizIds] = useState<string[]>([]);
  const [extractIds, setExtractIds] = useState<string[]>([]);
  const [excelId, setExcelId] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  const [question, setQuestion] = useState("");
  const [compare, setCompare] = useState<CompareResult | null>(null);

  const [quizCount, setQuizCount] = useState(8);
  const [quizKind, setQuizKind] = useState<"mixed" | "multiple" | "open" | "flashcard">("mixed");
  const [quiz, setQuiz] = useState<QuizItem[]>([]);
  const [revealed, setRevealed] = useState<Record<string, boolean>>({});
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [checks, setChecks] = useState<Record<string, QuizCheck>>({});

  const [schemaHint, setSchemaHint] = useState(
    "Estrai requisiti tecnici, date e valori numerici.",
  );
  const [extract, setExtract] = useState<ExtractResult | null>(null);
  const [excelQuestion, setExcelQuestion] = useState("Qual è il valore medio della colonna prezzo?");
  const [excel, setExcel] = useState<ExcelResult | null>(null);
  const [findings, setFindings] = useState<SecurityFinding[]>([]);

  useEffect(() => {
    api.documents
      .list()
      .then(setDocuments)
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : "Appunti non disponibili."),
      );
  }, []);

  useEffect(() => {
    if (tab !== "security") return;
    api.security
      .findings()
      .then(setFindings)
      .catch((err: unknown) =>
        setError(err instanceof Error ? err.message : "Rilevamenti non disponibili."),
      );
  }, [tab]);

  async function runCompare() {
    if (compareIds.length < 2) {
      setError("Seleziona almeno due appunti da confrontare.");
      return;
    }
    setBusy("compare");
    setError("");
    try {
      setCompare(await api.intelligence.compare(compareIds, question));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Confronto non riuscito.");
    } finally {
      setBusy("");
    }
  }

  async function runQuiz() {
    setBusy("quiz");
    setError("");
    try {
      const result = await api.intelligence.quiz(quizIds, quizCount, quizKind);
      setQuiz(result.items);
      setRevealed({});
      setAnswers({});
      setChecks({});
    } catch (err) {
      setError(err instanceof Error ? err.message : "Generazione quiz non riuscita.");
    } finally {
      setBusy("");
    }
  }

  async function checkQuiz(item: QuizItem) {
    setBusy(item.id);
    try {
      const result = await api.intelligence.checkQuiz({
        question: item.question,
        expected_answer: item.answer,
        user_answer: answers[item.id] || "",
        source: item.source,
      });
      setChecks((current) => ({ ...current, [item.id]: result }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Verifica non riuscita.");
    } finally {
      setBusy("");
    }
  }

  async function runExtract() {
    setBusy("extract");
    setError("");
    try {
      setExtract(await api.intelligence.extract(extractIds, schemaHint));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Estrazione non riuscita.");
    } finally {
      setBusy("");
    }
  }

  async function runExcel() {
    if (!excelId) {
      setError("Seleziona un file Excel.");
      return;
    }
    setBusy("excel");
    setError("");
    try {
      setExcel(await api.intelligence.excel(excelId, excelQuestion));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Analisi Excel non riuscita.");
    } finally {
      setBusy("");
    }
  }

  const filenameById = new Map(documents.map((doc) => [doc.id, doc.filename]));

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold tracking-tight text-slate-900">Strumenti di studio</h2>
        <p className="mt-1 text-sm text-slate-500">
          Quiz, flashcard, confronto ed estrazione basati solo sui tuoi appunti.
        </p>
      </div>

      {error && <Alert variant="error" message={error} onClose={() => setError("")} />}

      <div className="flex flex-wrap gap-2">
        {tabs.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            type="button"
            onClick={() => setTab(id)}
            className={`inline-flex items-center gap-2 rounded-xl px-3.5 py-2 text-sm font-medium transition ${
              tab === id
                ? "bg-brand-600 text-white shadow-sm"
                : "border border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
            }`}
          >
            <Icon size={16} />
            {label}
          </button>
        ))}
      </div>

      {tab === "compare" && (
        <div className="grid gap-6 lg:grid-cols-3">
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
            <h3 className="mb-3 text-base font-semibold text-slate-900">Appunti da confrontare</h3>
            <DocumentPicker documents={documents} selected={compareIds} onChange={setCompareIds} max={4} />
            <input
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              placeholder="Aspetto da confrontare (facoltativo)"
              className="input-field mt-4"
            />
            <button type="button" onClick={() => void runCompare()} disabled={busy === "compare"} className="btn-primary mt-4 w-full">
              {busy === "compare" ? <Spinner size={18} label="Confronto…" /> : <><Play size={16} /> Confronta</>}
            </button>
          </section>
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card lg:col-span-2">
            {!compare ? (
              <p className="text-sm text-slate-500">Seleziona gli appunti e avvia il confronto.</p>
            ) : (
              <>
                <p className="text-sm leading-relaxed text-slate-700">{compare.summary}</p>
                <div className="mt-4 overflow-x-auto">
                  <table className="min-w-full divide-y divide-slate-200 text-sm">
                    <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500">
                      <tr>
                        <th className="px-3 py-2">Aspetto</th>
                        {compareIds.map((id) => (
                          <th key={id} className="px-3 py-2">{filenameById.get(id) ?? id.slice(0, 8)}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {compare.rows.map((row, index) => (
                        <tr key={`${row.aspect}-${index}`}>
                          <td className="px-3 py-2 font-medium text-slate-800">{row.aspect}</td>
                          {compareIds.map((id) => (
                            <td key={id} className="px-3 py-2 text-slate-600">
                              {row.values[id] ?? row.values[filenameById.get(id) ?? ""] ?? "—"}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <SourceList sources={compare.sources} />
              </>
            )}
          </section>
        </div>
      )}

      {tab === "quiz" && (
        <div className="grid gap-6 lg:grid-cols-3">
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
            <h3 className="mb-3 text-base font-semibold text-slate-900">Genera quiz</h3>
            <DocumentPicker documents={documents} selected={quizIds} onChange={setQuizIds} />
            <div className="mt-4 grid grid-cols-2 gap-2">
              <label className="text-sm">
                <span className="mb-1 block font-medium text-slate-700">Domande</span>
                <input
                  type="number"
                  min={1}
                  max={20}
                  value={quizCount}
                  onChange={(event) => setQuizCount(Number(event.target.value))}
                  className="input-field"
                />
              </label>
              <label className="text-sm">
                <span className="mb-1 block font-medium text-slate-700">Tipo</span>
                <select
                  value={quizKind}
                  onChange={(event) => setQuizKind(event.target.value as typeof quizKind)}
                  className="input-field"
                >
                  <option value="mixed">Misto</option>
                  <option value="multiple">Multipla</option>
                  <option value="open">Aperta</option>
                  <option value="flashcard">Flashcard</option>
                </select>
              </label>
            </div>
            <button type="button" onClick={() => void runQuiz()} disabled={busy === "quiz"} className="btn-primary mt-4 w-full">
              {busy === "quiz" ? <Spinner size={18} label="Generazione…" /> : <><Play size={16} /> Genera</>}
            </button>
          </section>
          <section className="space-y-3 lg:col-span-2">
            {quiz.length === 0 ? (
              <div className="rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-500 shadow-card">
                Nessun quiz generato.
              </div>
            ) : (
              quiz.map((item, index) => (
                <article key={item.id} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
                  <div className="flex items-start justify-between gap-3">
                    <p className="font-medium text-slate-900">{index + 1}. {item.question}</p>
                    <span className="rounded-md bg-brand-50 px-2 py-1 text-[11px] font-semibold text-brand-700">
                      {item.type === "multiple" ? "Multipla" : item.type === "open" ? "Aperta" : "Flashcard"}
                    </span>
                  </div>
                  {item.options.length > 0 && (
                    <ul className="mt-3 space-y-1 text-sm text-slate-600">
                      {item.options.map((option, optionIndex) => (
                        <li key={optionIndex}>• {option}</li>
                      ))}
                    </ul>
                  )}
                  <div className="mt-3 flex flex-wrap items-center gap-2">
                    <button type="button" onClick={() => setRevealed((current) => ({ ...current, [item.id]: !current[item.id] }))} className="btn-ghost">
                      {revealed[item.id] ? "Nascondi risposta" : "Mostra risposta"}
                    </button>
                    {item.type !== "multiple" && (
                      <input
                        value={answers[item.id] || ""}
                        onChange={(event) => setAnswers((current) => ({ ...current, [item.id]: event.target.value }))}
                        placeholder="La tua risposta"
                        className="input-field max-w-xs"
                      />
                    )}
                    {item.type !== "multiple" && (
                      <button type="button" onClick={() => void checkQuiz(item)} disabled={busy === item.id} className="btn-primary">
                        Verifica
                      </button>
                    )}
                  </div>
                  {revealed[item.id] && (
                    <div className="mt-3 rounded-xl bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
                      <strong>Risposta:</strong> {item.answer}
                      {item.explanation && <p className="mt-1 text-xs">{item.explanation}</p>}
                    </div>
                  )}
                  {checks[item.id] && (
                    <div className={`mt-3 rounded-xl px-3 py-2 text-sm ${checks[item.id].correct ? "bg-emerald-50 text-emerald-800" : "bg-amber-50 text-amber-800"}`}>
                      {checks[item.id].correct ? "Risposta corretta." : "Risposta da rivedere."} {checks[item.id].feedback}
                    </div>
                  )}
                  <SourceList sources={item.source ? [item.source] : []} />
                </article>
              ))
            )}
          </section>
        </div>
      )}

      {tab === "extract" && (
        <div className="grid gap-6 lg:grid-cols-3">
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
            <h3 className="mb-3 text-base font-semibold text-slate-900">Estrazione strutturata</h3>
            <DocumentPicker documents={documents} selected={extractIds} onChange={setExtractIds} />
            <textarea
              value={schemaHint}
              onChange={(event) => setSchemaHint(event.target.value)}
              rows={4}
              className="input-field mt-4"
              placeholder="Cosa vuoi estrarre?"
            />
            <button type="button" onClick={() => void runExtract()} disabled={busy === "extract"} className="btn-primary mt-4 w-full">
              {busy === "extract" ? <Spinner size={18} label="Estrazione…" /> : <><Play size={16} /> Estrai</>}
            </button>
          </section>
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card lg:col-span-2">
            {!extract ? (
              <p className="text-sm text-slate-500">Configura l&apos;estrazione e avvia l&apos;analisi.</p>
            ) : (
              <>
                <div className="flex flex-wrap gap-2">
                  <button type="button" onClick={() => downloadFile(extract.csv, "docusense-estrazione.csv", "text/csv;charset=utf-8")} className="btn-ghost">
                    <Download size={16} /> Esporta CSV
                  </button>
                  <button type="button" onClick={() => downloadFile(toExcelHtml(extract.data), "docusense-estrazione.xls", "application/vnd.ms-excel")} className="btn-ghost">
                    <Download size={16} /> Esporta Excel
                  </button>
                </div>
                <pre className="mt-4 max-h-96 overflow-auto rounded-xl bg-slate-900 p-4 text-xs leading-relaxed text-slate-100">
                  {JSON.stringify(extract.data, null, 2)}
                </pre>
                <SourceList sources={extract.sources} />
              </>
            )}
          </section>
        </div>
      )}

      {tab === "excel" && (
        <div className="grid gap-6 lg:grid-cols-3">
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
            <h3 className="mb-3 text-base font-semibold text-slate-900">Analisi Excel</h3>
            <label className="block text-sm">
              <span className="mb-1 block font-medium text-slate-700">Foglio di calcolo</span>
              <select value={excelId} onChange={(event) => setExcelId(event.target.value)} className="input-field">
                <option value="">Seleziona un file</option>
                {documents.filter((doc) => doc.file_type === "xlsx" && doc.status === "ready").map((doc) => (
                  <option key={doc.id} value={doc.id}>{doc.filename}</option>
                ))}
              </select>
            </label>
            <textarea
              value={excelQuestion}
              onChange={(event) => setExcelQuestion(event.target.value)}
              rows={3}
              className="input-field mt-4"
            />
            <button type="button" onClick={() => void runExcel()} disabled={busy === "excel"} className="btn-primary mt-4 w-full">
              {busy === "excel" ? <Spinner size={18} label="Analisi…" /> : <><Play size={16} /> Analizza</>}
            </button>
          </section>
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card lg:col-span-2">
            {!excel ? (
              <p className="text-sm text-slate-500">Domande utili: media, somma, massimo, minimo, conteggio di una colonna.</p>
            ) : (
              <>
                <p className="rounded-xl bg-brand-50 px-4 py-3 text-sm font-medium text-brand-900">{excel.answer}</p>
                <pre className="mt-4 overflow-auto rounded-xl bg-slate-50 p-3 text-xs text-slate-600">
                  {JSON.stringify(excel.details, null, 2)}
                </pre>
                <SourceList sources={excel.sources} />
              </>
            )}
          </section>
        </div>
      )}

      {tab === "security" && (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card sm:p-6">
          <h3 className="mb-4 text-base font-semibold text-slate-900">Document Security Scan</h3>
          {findings.length === 0 ? (
            <p className="text-sm text-slate-500">Nessun rilevamento di sicurezza negli appunti disponibili.</p>
          ) : (
            <div className="space-y-2">
              {findings.map((finding) => (
                <div key={finding.id} className="flex flex-wrap items-start gap-3 rounded-xl border border-slate-200 px-4 py-3">
                  <span className={`rounded-md px-2 py-1 text-[11px] font-bold uppercase ${
                    finding.severity === "high"
                      ? "bg-red-50 text-red-700"
                      : finding.severity === "medium"
                        ? "bg-amber-50 text-amber-700"
                        : "bg-slate-100 text-slate-600"
                  }`}>
                    {finding.severity}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium text-slate-800">
                      {finding.document_filename || "Appunto"} · {finding.location}
                    </p>
                    <p className="mt-0.5 text-xs text-slate-500">{finding.snippet}</p>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
