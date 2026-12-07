"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type {
  CompareResult,
  Document,
  ExcelResult,
  ExtractResult,
  QuizCheck,
  QuizItem,
  SecurityFinding,
} from "@/lib/types";

export type ToolTab = "compare" | "quiz" | "extract" | "excel" | "security";

export function useTools() {
  const [tab, setTab] = useState<ToolTab>("compare");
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
  const [quizKind, setQuizKind] = useState<"mixed" | "multiple" | "open" | "flashcard">(
    "mixed",
  );
  const [quiz, setQuiz] = useState<QuizItem[]>([]);
  const [revealed, setRevealed] = useState<Record<string, boolean>>({});
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [checks, setChecks] = useState<Record<string, QuizCheck>>({});

  const [schemaHint, setSchemaHint] = useState(
    "Estrai requisiti tecnici, date e valori numerici.",
  );
  const [extract, setExtract] = useState<ExtractResult | null>(null);
  const [excelQuestion, setExcelQuestion] = useState(
    "Qual è il valore medio della colonna prezzo?",
  );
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

  return {
    tab,
    setTab,
    documents,
    compareIds,
    setCompareIds,
    quizIds,
    setQuizIds,
    extractIds,
    setExtractIds,
    excelId,
    setExcelId,
    busy,
    error,
    setError,
    question,
    setQuestion,
    compare,
    quizCount,
    setQuizCount,
    quizKind,
    setQuizKind,
    quiz,
    revealed,
    setRevealed,
    answers,
    setAnswers,
    checks,
    schemaHint,
    setSchemaHint,
    extract,
    excelQuestion,
    setExcelQuestion,
    excel,
    findings,
    filenameById,
    runCompare,
    runQuiz,
    checkQuiz,
    runExtract,
    runExcel,
  };
}

export type ToolsState = ReturnType<typeof useTools>;
