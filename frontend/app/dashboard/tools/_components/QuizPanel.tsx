"use client";

import { Play } from "lucide-react";
import Spinner from "@/components/Spinner";
import DocumentPicker from "./DocumentPicker";
import SourceList from "./SourceList";
import type { ToolsState } from "../_hooks/useTools";

type Props = {
  tools: ToolsState;
};

export default function QuizPanel({ tools }: Props) {
  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
        <h3 className="mb-3 text-base font-semibold text-slate-900">Genera quiz</h3>
        <DocumentPicker
          documents={tools.documents}
          selected={tools.quizIds}
          onChange={tools.setQuizIds}
        />
        <div className="mt-4 grid grid-cols-2 gap-2">
          <label className="text-sm">
            <span className="mb-1 block font-medium text-slate-700">Domande</span>
            <input
              type="number"
              min={1}
              max={20}
              value={tools.quizCount}
              onChange={(event) => tools.setQuizCount(Number(event.target.value))}
              className="input-field"
            />
          </label>
          <label className="text-sm">
            <span className="mb-1 block font-medium text-slate-700">Tipo</span>
            <select
              value={tools.quizKind}
              onChange={(event) =>
                tools.setQuizKind(event.target.value as typeof tools.quizKind)
              }
              className="input-field"
            >
              <option value="mixed">Misto</option>
              <option value="multiple">Multipla</option>
              <option value="open">Aperta</option>
              <option value="flashcard">Flashcard</option>
            </select>
          </label>
        </div>
        <button
          type="button"
          onClick={() => void tools.runQuiz()}
          disabled={tools.busy === "quiz"}
          className="btn-primary mt-4 w-full"
        >
          {tools.busy === "quiz" ? (
            <Spinner size={18} label="Generazione…" />
          ) : (
            <>
              <Play size={16} /> Genera
            </>
          )}
        </button>
      </section>
      <section className="space-y-3 lg:col-span-2">
        {tools.quiz.length === 0 ? (
          <div className="rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-500 shadow-card">
            Nessun quiz generato.
          </div>
        ) : (
          tools.quiz.map((item, index) => (
            <article
              key={item.id}
              className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card"
            >
              <div className="flex items-start justify-between gap-3">
                <p className="font-medium text-slate-900">
                  {index + 1}. {item.question}
                </p>
                <span className="rounded-md bg-brand-50 px-2 py-1 text-[11px] font-semibold text-brand-700">
                  {item.type === "multiple"
                    ? "Multipla"
                    : item.type === "open"
                      ? "Aperta"
                      : "Flashcard"}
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
                <button
                  type="button"
                  onClick={() =>
                    tools.setRevealed((current) => ({
                      ...current,
                      [item.id]: !current[item.id],
                    }))
                  }
                  className="btn-ghost"
                >
                  {tools.revealed[item.id] ? "Nascondi risposta" : "Mostra risposta"}
                </button>
                {item.type !== "multiple" && (
                  <input
                    value={tools.answers[item.id] || ""}
                    onChange={(event) =>
                      tools.setAnswers((current) => ({
                        ...current,
                        [item.id]: event.target.value,
                      }))
                    }
                    placeholder="La tua risposta"
                    className="input-field max-w-xs"
                  />
                )}
                {item.type !== "multiple" && (
                  <button
                    type="button"
                    onClick={() => void tools.checkQuiz(item)}
                    disabled={tools.busy === item.id}
                    className="btn-primary"
                  >
                    Verifica
                  </button>
                )}
              </div>
              {tools.revealed[item.id] && (
                <div className="mt-3 rounded-xl bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
                  <strong>Risposta:</strong> {item.answer}
                  {item.explanation && (
                    <p className="mt-1 text-xs">{item.explanation}</p>
                  )}
                </div>
              )}
              {tools.checks[item.id] && (
                <div
                  className={`mt-3 rounded-xl px-3 py-2 text-sm ${
                    tools.checks[item.id].correct
                      ? "bg-emerald-50 text-emerald-800"
                      : "bg-amber-50 text-amber-800"
                  }`}
                >
                  {tools.checks[item.id].correct
                    ? "Risposta corretta."
                    : "Risposta da rivedere."}{" "}
                  {tools.checks[item.id].feedback}
                </div>
              )}
              <SourceList sources={item.source ? [item.source] : []} />
            </article>
          ))
        )}
      </section>
    </div>
  );
}
