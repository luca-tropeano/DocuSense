import { Loader2 } from "lucide-react";

interface SpinnerProps {
  size?: number;
  className?: string;
  label?: string;
}

export default function Spinner({
  size = 20,
  className = "",
  label,
}: SpinnerProps) {
  return (
    <span className={`inline-flex items-center gap-2 ${className}`} role="status">
      <Loader2 size={size} className="animate-spin text-brand-600" />
      {label ? <span>{label}</span> : <span className="sr-only">Caricamento</span>}
    </span>
  );
}
