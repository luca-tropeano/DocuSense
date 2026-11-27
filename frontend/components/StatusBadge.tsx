import type { DocStatus } from "@/lib/types";
import { statusLabel } from "@/lib/format";

const styles: Record<DocStatus, string> = {
  pending: "bg-amber-50 text-amber-700 ring-amber-200",
  processing: "bg-sky-50 text-sky-700 ring-sky-200",
  ready: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  needs_review: "bg-orange-50 text-orange-700 ring-orange-200",
  failed: "bg-red-50 text-red-700 ring-red-200",
};

const dots: Record<DocStatus, string> = {
  pending: "bg-amber-500",
  processing: "bg-sky-500 animate-pulse",
  ready: "bg-emerald-500",
  needs_review: "bg-orange-500 animate-pulse",
  failed: "bg-red-500",
};

export default function StatusBadge({ status }: { status: DocStatus }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ring-1 ring-inset ${styles[status] ?? styles.pending}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${dots[status] ?? dots.pending}`} />
      {statusLabel(status)}
    </span>
  );
}
