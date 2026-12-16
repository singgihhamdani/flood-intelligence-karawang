"use client";

import { MapPin, Menu, Search } from "lucide-react";

import { StatusBadge } from "@/components/feedback/status-badge";
import { Button } from "@/components/ui/button";
import { useCurrentRegion, useOverview } from "@/lib/api/queries";

interface AppTopbarProps {
  onOpenMobileMenu: () => void;
  onOpenCommandPalette: () => void;
}

export function AppTopbar({ onOpenMobileMenu, onOpenCommandPalette }: AppTopbarProps) {
  const { data: region } = useCurrentRegion();
  const { data: overview, isLoading: overviewLoading } = useOverview();

  const freshnessStatus = overviewLoading
    ? "processing"
    : (overview?.freshness.status ?? "unavailable");

  return (
    <header className="flex h-12 shrink-0 items-center justify-between gap-3 border-b border-border bg-background px-3 md:px-4">
      <div className="flex min-w-0 items-center gap-2">
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="h-8 w-8 md:hidden"
          onClick={onOpenMobileMenu}
          aria-label="Buka menu navigasi"
        >
          <Menu className="h-4 w-4" />
        </Button>

        <button
          type="button"
          onClick={onOpenCommandPalette}
          className="flex h-8 w-56 items-center justify-between gap-2 rounded-md border border-border bg-surface px-2.5 text-xs text-muted-foreground transition-colors hover:border-primary/40 hover:text-foreground sm:w-72"
        >
          <span className="inline-flex items-center gap-2 truncate">
            <Search className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span className="truncate">Cari wilayah atau halaman...</span>
          </span>
          <kbd className="hidden rounded border border-border bg-background px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground sm:inline">
            Ctrl K
          </kbd>
        </button>
      </div>

      <div className="flex items-center gap-2">
        <div className="hidden items-center gap-1.5 rounded-md border border-border bg-surface px-2.5 py-1 text-xs text-foreground lg:flex">
          <MapPin className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
          <span className="font-medium">{region?.name ?? "Kabupaten Karawang"}</span>
          <span className="text-muted-foreground tabular-nums">
            · EPSG:{region?.metric_epsg ?? 32748} · WIB
          </span>
        </div>

        <div
          className="flex items-center gap-1.5"
          title={overview?.freshness.note ?? "Status ketersediaan data di database"}
        >
          <span className="hidden text-[11px] text-muted-foreground sm:inline">Data:</span>
          <StatusBadge
            status={freshnessStatus}
            labelOverride={
              overviewLoading
                ? "Memeriksa"
                : overview
                  ? `${overview.freshness.available_datasets}/${overview.freshness.total_planned_datasets} dataset`
                  : "Belum terhubung"
            }
          />
        </div>
      </div>
    </header>
  );
}
