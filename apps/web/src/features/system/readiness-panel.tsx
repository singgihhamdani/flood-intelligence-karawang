"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Database,
  HardDrive,
  Loader2,
  MapPin,
  RefreshCw,
  XCircle,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

interface DatabaseCheck {
  status: string;
  postgres_version?: string;
  postgis_version?: string;
  extensions?: string[];
  missing_extensions?: string[];
  error?: string;
}

interface StorageCheck {
  status: string;
  backend?: string;
  location?: string;
  writable?: boolean;
}

interface RegionCheck {
  status: string;
  code: string;
  name: string;
  metric_epsg: number;
  timezone: string;
  default_view_is_approximate: boolean;
}

interface ReadinessChecks {
  database?: DatabaseCheck;
  storage?: StorageCheck;
  region?: RegionCheck;
}

type ReadinessState =
  | { kind: "loading" }
  | { kind: "ready"; checks: ReadinessChecks; checkedAt: string }
  | { kind: "degraded"; detail: string; checks?: ReadinessChecks; checkedAt: string }
  | { kind: "unreachable"; detail: string; checkedAt: string };

function formatWibTime(date: Date): string {
  return new Intl.DateTimeFormat("id-ID", {
    timeZone: "Asia/Jakarta",
    dateStyle: "medium",
    timeStyle: "medium",
  }).format(date);
}

async function loadReadiness(): Promise<ReadinessState> {
  try {
    const response = await fetch("/api/v1/health/ready", {
      cache: "no-store",
      headers: { Accept: "application/json" },
    });
    const payload = (await response.json()) as {
      data?: { status?: string; checks?: ReadinessChecks };
      detail?: string;
      checks?: ReadinessChecks;
    };
    const checkedAt = `${formatWibTime(new Date())} WIB`;

    if (response.ok && payload.data?.status === "ready") {
      return {
        kind: "ready",
        checks: payload.data.checks ?? {},
        checkedAt,
      };
    }

    return {
      kind: "degraded",
      detail: payload.detail ?? `Layanan mengembalikan status HTTP ${response.status}.`,
      checks: payload.checks ?? payload.data?.checks,
      checkedAt,
    };
  } catch {
    return {
      kind: "unreachable",
      detail:
        "Tidak dapat menghubungi API melalui rewrite /api/v1/health/ready. Pastikan container Docker (db, api, tiler) sedang berjalan.",
      checkedAt: `${formatWibTime(new Date())} WIB`,
    };
  }
}

export function ReadinessPanel() {
  const [state, setState] = useState<ReadinessState>({ kind: "loading" });
  const [detailsOpen, setDetailsOpen] = useState(false);

  useEffect(() => {
    let cancelled = false;
    void loadReadiness().then((nextState) => {
      if (!cancelled) {
        setState(nextState);
      }
    });
    return () => {
      cancelled = true;
    };
  }, []);

  const handleRefresh = useCallback(async () => {
    setState({ kind: "loading" });
    const nextState = await loadReadiness();
    setState(nextState);
  }, []);

  if (state.kind === "loading") {
    return (
      <div
        role="status"
        className="flex items-center justify-between gap-3 rounded-xl border border-border/75 bg-background/80 px-4 py-2.5 text-xs text-muted-foreground"
      >
        <span className="inline-flex items-center gap-2">
          <Loader2 className="h-3.5 w-3.5 animate-spin text-primary" aria-hidden="true" />
          <span>Memeriksa kesiapan backend...</span>
        </span>
      </div>
    );
  }

  // When healthy, show a calm 1-line status strip so technical diagnostics stay unobtrusive.
  // Automatically expands into the full diagnostic card when degraded/unreachable.
  if (state.kind === "ready" && !detailsOpen) {
    const regionName = state.checks.region?.name ?? "Kabupaten Karawang";
    return (
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border/75 bg-background/85 px-4 py-2.5 text-xs shadow-[0_1px_2px_rgba(15,23,42,0.02)]">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-muted-foreground">
          <span className="inline-flex items-center gap-1.5 font-medium text-foreground">
            <CheckCircle2 className="h-3.5 w-3.5 text-success" aria-hidden="true" />
            Sistem siap
          </span>
          <span aria-hidden="true">·</span>
          <span>PostGIS, penyimpanan raster &amp; wilayah {regionName} aktif</span>
          <span className="hidden text-muted-foreground/80 tabular-nums sm:inline">
            · Diperiksa {state.checkedAt}
          </span>
        </div>

        <div className="flex items-center gap-1">
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="h-7 gap-1 px-2 text-xs text-muted-foreground hover:text-foreground"
            onClick={() => setDetailsOpen(true)}
            aria-expanded={false}
          >
            <span>Detail teknis</span>
            <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="h-7 w-7 text-muted-foreground hover:text-foreground"
            onClick={() => void handleRefresh()}
            aria-label="Periksa ulang kesiapan backend"
            title="Periksa ulang kesiapan backend"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          </Button>
        </div>
      </div>
    );
  }

  const checks = state.kind === "ready" || state.kind === "degraded" ? state.checks : undefined;

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-4 pb-3">
        <div className="space-y-1">
          <CardTitle className="text-sm">Status Kesiapan Backend (Readiness)</CardTitle>
          <CardDescription className="text-xs">
            Diperiksa langsung melalui rewrite same-origin{" "}
            <code className="rounded bg-surface px-1.5 py-0.5 text-[11px] text-foreground">
              GET /api/v1/health/ready
            </code>
          </CardDescription>
        </div>

        <div className="flex items-center gap-2">
          {state.kind === "ready" && (
            <Badge variant="success">
              <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
              Siap
            </Badge>
          )}
          {state.kind === "degraded" && (
            <Badge variant="warning">
              <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
              Sebagian gagal
            </Badge>
          )}
          {state.kind === "unreachable" && (
            <Badge variant="danger">
              <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
              Tidak terhubung
            </Badge>
          )}

          <Button
            type="button"
            variant="outline"
            size="sm"
            className="h-7 text-xs"
            onClick={() => void handleRefresh()}
          >
            <RefreshCw className="h-3 w-3" aria-hidden="true" />
            Periksa ulang
          </Button>

          {state.kind === "ready" && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="h-7 gap-1 px-2 text-xs text-muted-foreground hover:text-foreground"
              onClick={() => setDetailsOpen(false)}
              aria-expanded={true}
            >
              <span>Ringkas</span>
              <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
            </Button>
          )}
        </div>
      </CardHeader>

      <CardContent className="space-y-3">
        {(state.kind === "unreachable" || state.kind === "degraded") && (
          <div className="rounded-lg border border-warning/30 bg-warning/10 p-3 text-xs text-foreground">
            {state.detail}
          </div>
        )}

        <div className="grid gap-3 md:grid-cols-3">
          <div className="rounded-lg bg-surface p-3.5">
            <div className="mb-1.5 flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
                <Database className="h-3.5 w-3.5" aria-hidden="true" />
                Database &amp; PostGIS
              </span>
              {checks?.database?.status === "ok" ? (
                <span className="inline-flex items-center gap-1 text-[11px] font-medium text-success">
                  <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                  OK
                </span>
              ) : (
                <Badge variant="secondary">
                  <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                  Belum tersedia
                </Badge>
              )}
            </div>
            <p className="text-xs font-medium text-foreground tabular-nums">
              {checks?.database?.postgis_version
                ? checks.database.postgis_version.split(" ")[0]
                : "Data belum tersedia"}
            </p>
            <p className="mt-1 text-[11px] text-muted-foreground">
              {checks?.database?.extensions?.length
                ? `Ekstensi: ${checks.database.extensions.join(", ")}`
                : "Menunggu koneksi PostGIS"}
            </p>
          </div>

          <div className="rounded-lg bg-surface p-3.5">
            <div className="mb-1.5 flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
                <HardDrive className="h-3.5 w-3.5" aria-hidden="true" />
                Penyimpanan Raster
              </span>
              {checks?.storage?.status === "ok" ? (
                <span className="inline-flex items-center gap-1 text-[11px] font-medium text-success">
                  <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                  OK
                </span>
              ) : (
                <Badge variant="secondary">
                  <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                  Belum tersedia
                </Badge>
              )}
            </div>
            <p className="text-xs font-medium text-foreground">
              {checks?.storage?.backend
                ? `Backend: ${checks.storage.backend} (prototype)`
                : "Data belum tersedia"}
            </p>
            <p className="mt-1 truncate text-[11px] text-muted-foreground">
              {checks?.storage?.location ?? "Volume Docker storage_data"}
            </p>
          </div>

          <div className="rounded-lg bg-surface p-3.5">
            <div className="mb-1.5 flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
                <MapPin className="h-3.5 w-3.5" aria-hidden="true" />
                Wilayah Aktif
              </span>
              {checks?.region?.status === "ok" ? (
                <span className="inline-flex items-center gap-1 text-[11px] font-medium text-success">
                  <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                  OK
                </span>
              ) : (
                <Badge variant="secondary">
                  <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                  Belum tersedia
                </Badge>
              )}
            </div>
            <p className="text-xs font-medium text-foreground">
              {checks?.region?.name ?? "Data belum tersedia"}
            </p>
            <p className="mt-1 text-[11px] text-muted-foreground tabular-nums">
              {checks?.region
                ? `EPSG:${checks.region.metric_epsg} · ${checks.region.timezone}`
                : "Menunggu konfigurasi wilayah"}
            </p>
          </div>
        </div>

        <p className="text-[11px] text-muted-foreground tabular-nums">
          Terakhir diperiksa: {state.checkedAt}
        </p>
      </CardContent>
    </Card>
  );
}
