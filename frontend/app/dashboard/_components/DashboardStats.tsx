"use client";

import {
  AlertTriangle,
  CheckCircle2,
  FolderOpen,
  Layers3,
  ShieldAlert,
} from "lucide-react";
import StatCard from "@/components/StatCard";
import type { Document } from "@/lib/types";

type Props = {
  documents: Document[];
};

export default function DashboardStats({ documents }: Props) {
  const readyCount = documents.filter((doc) => doc.status === "ready").length;
  const reviewCount = documents.filter((doc) => doc.status === "needs_review").length;
  const failedCount = documents.filter((doc) => doc.status === "failed").length;
  const chunkCount = documents.reduce((sum, doc) => sum + (doc.chunk_count || 0), 0);

  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <StatCard
        label="Appunti"
        value={documents.length}
        icon={FolderOpen}
        hint="Versioni correnti"
      />
      <StatCard
        label="Brani cercabili"
        value={chunkCount}
        icon={Layers3}
        hint="Paragrafi e pagine indicizzati"
        tone="slate"
      />
      <StatCard
        label="Pronti"
        value={readyCount}
        icon={CheckCircle2}
        hint="Appunti utilizzabili"
        tone="emerald"
      />
      <StatCard
        label={reviewCount ? "Da verificare" : "Da controllare"}
        value={reviewCount || failedCount}
        icon={reviewCount ? ShieldAlert : AlertTriangle}
        hint={reviewCount ? "Rilevamenti di sicurezza" : "Appunti da ricontrollare"}
        tone={reviewCount ? "amber" : "red"}
      />
    </div>
  );
}
