"use client";

import {
  Braces,
  GitCompareArrows,
  ListChecks,
  ShieldAlert,
  Table2,
} from "lucide-react";
import Alert from "@/components/Alert";
import ComparePanel from "./_components/ComparePanel";
import ExcelPanel from "./_components/ExcelPanel";
import ExtractPanel from "./_components/ExtractPanel";
import QuizPanel from "./_components/QuizPanel";
import SecurityPanel from "./_components/SecurityPanel";
import { useTools, type ToolTab } from "./_hooks/useTools";

const tabs: { id: ToolTab; label: string; icon: typeof Braces }[] = [
  { id: "compare", label: "Confronta appunti", icon: GitCompareArrows },
  { id: "quiz", label: "Quiz e flashcard", icon: ListChecks },
  { id: "extract", label: "Estrai dati e formule", icon: Braces },
  { id: "excel", label: "Tabelle Excel", icon: Table2 },
  { id: "security", label: "Controllo dati sensibili", icon: ShieldAlert },
];

export default function ToolsPage() {
  const tools = useTools();

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold tracking-tight text-slate-900">
          Strumenti di studio
        </h2>
        <p className="mt-1 text-sm text-slate-500">
          Quiz, flashcard, confronto ed estrazione basati solo sui tuoi appunti.
        </p>
      </div>

      {tools.error && (
        <Alert
          variant="error"
          message={tools.error}
          onClose={() => tools.setError("")}
        />
      )}

      <div className="flex flex-wrap gap-2">
        {tabs.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            type="button"
            onClick={() => tools.setTab(id)}
            className={`inline-flex items-center gap-2 rounded-xl px-3.5 py-2 text-sm font-medium transition ${
              tools.tab === id
                ? "bg-brand-600 text-white shadow-sm"
                : "border border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
            }`}
          >
            <Icon size={16} />
            {label}
          </button>
        ))}
      </div>

      {tools.tab === "compare" && <ComparePanel tools={tools} />}
      {tools.tab === "quiz" && <QuizPanel tools={tools} />}
      {tools.tab === "extract" && <ExtractPanel tools={tools} />}
      {tools.tab === "excel" && <ExcelPanel tools={tools} />}
      {tools.tab === "security" && <SecurityPanel tools={tools} />}
    </div>
  );
}
