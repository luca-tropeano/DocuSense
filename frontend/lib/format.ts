import type { DocStatus, Document } from "@/lib/types";

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  const index = Math.min(
    Math.floor(Math.log(bytes) / Math.log(1024)),
    units.length - 1,
  );
  const value = bytes / Math.pow(1024, index);
  return `${value.toFixed(index === 0 ? 0 : 1).replace(".", ",")} ${units[index]}`;
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat("it-IT", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

export function statusLabel(status: DocStatus): string {
  const labels: Record<DocStatus, string> = {
    pending: "In attesa",
    processing: "Elaborazione",
    ready: "Pronto",
    needs_review: "Da verificare",
    failed: "Fallito",
  };
  return labels[status] ?? status;
}

export function typeLabel(type: Document["file_type"] | string): string {
  const labels: Record<string, string> = {
    pdf: "PDF",
    docx: "Word",
    xlsx: "Excel",
    txt: "Testo",
  };
  return labels[type] ?? String(type).toUpperCase();
}

type LocationInput = {
  location?: string | null;
  page_number?: number | null;
  sheet_name?: string | null;
  paragraph_index?: number | null;
  row_number?: number | null;
};

export function locationLabel(item: LocationInput): string {
  const parts: string[] = [];
  if (item.page_number != null) parts.push(`Pagina ${item.page_number}`);
  if (item.sheet_name) parts.push(`Foglio “${item.sheet_name}”`);
  if (item.row_number != null) parts.push(`Riga ${item.row_number}`);
  if (item.paragraph_index != null)
    parts.push(`Paragrafo ${item.paragraph_index}`);
  if (parts.length > 0) return parts.join(" · ");
  return item.location || "Posizione non disponibile";
}

export function scorePercent(score: number): string {
  const normalized = score > 1 ? score : score * 100;
  return `${Math.round(normalized)}%`;
}
