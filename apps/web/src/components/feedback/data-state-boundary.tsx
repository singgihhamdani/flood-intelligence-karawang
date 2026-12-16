import type { ReactNode } from "react";
import { AlertTriangle, Database, Inbox, Loader2, RefreshCw, XCircle } from "lucide-react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export type DataBoundaryState = "loading" | "empty" | "error" | "unavailable" | "ready";

export interface DataStateBoundaryProps {
  state: DataBoundaryState;
  title?: string;
  description?: string;
  requiredData?: string;
  onRetry?: () => void;
  className?: string;
  children?: ReactNode;
}

export function DataStateBoundary({
  state,
  title,
  description,
  requiredData,
  onRetry,
  className,
  children,
}: DataStateBoundaryProps) {
  if (state === "ready") {
    return <>{children}</>;
  }

  const config = {
    loading: {
      icon: Loader2,
      iconClass: "text-primary animate-spin",
      defaultTitle: "Memuat data...",
      defaultDescription: "Mengambil data terbaru dari server.",
      borderClass: "border-border bg-surface",
    },
    empty: {
      icon: Inbox,
      iconClass: "text-muted-foreground",
      defaultTitle: "Tidak ada data yang cocok",
      defaultDescription: "Coba ubah filter wilayah, kelas bukti, atau rentang tanggal.",
      borderClass: "border-border bg-surface",
    },
    unavailable: {
      icon: Database,
      iconClass: "text-warning",
      defaultTitle: "Data belum tersedia",
      defaultDescription: "Dataset sumber belum diimpor ke database platform pada tahap ini.",
      borderClass: "border-warning/30 bg-warning/5",
    },
    error: {
      icon: XCircle,
      iconClass: "text-danger",
      defaultTitle: "Gagal memuat data",
      defaultDescription: "Terjadi kendala saat menghubungi API. Periksa koneksi layanan lokal.",
      borderClass: "border-danger/30 bg-danger/5",
    },
  }[state];

  const Icon = config.icon;

  return (
    <div
      role={state === "error" ? "alert" : "status"}
      className={cn(
        "flex flex-col items-start gap-2.5 rounded-lg border p-4 text-sm",
        config.borderClass,
        className,
      )}
    >
      <div className="flex items-center gap-2 font-medium text-foreground">
        <Icon className={cn("h-4 w-4 shrink-0", config.iconClass)} aria-hidden="true" />
        <span>{title ?? config.defaultTitle}</span>
      </div>
      <p className="text-xs leading-relaxed text-muted-foreground">
        {description ?? config.defaultDescription}
      </p>
      {requiredData && (
        <div className="flex items-start gap-1.5 rounded-md border border-border bg-background px-2.5 py-1.5 text-xs text-foreground">
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning" aria-hidden="true" />
          <span>
            <strong>Kebutuhan data:</strong> {requiredData}
          </span>
        </div>
      )}
      {onRetry && (
        <Button type="button" variant="outline" size="sm" onClick={onRetry}>
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          Coba lagi
        </Button>
      )}
    </div>
  );
}
