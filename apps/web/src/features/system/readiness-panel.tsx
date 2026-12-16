"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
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

  const checks = state.kind === "ready" || state.kind === "degraded" ? state.checks : undefined;

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <CardTitle>Status Kesiapan Backend (Readiness)</CardTitle>
          <CardDescription>
            Diperiksa langsung melalui rewrite same-origin{" "}
            <code className="rounded bg-surface px-1.5 py-0.5 text-xs text-foreground">
              GET /api/v1/health/ready
            </code>
          </CardDescription>
        </div>

        <div className="flex items-center gap-2">
          {state.kind === "loading" && (
            <Badge variant="secondary">
              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              Memeriksa
            </Badge>
          )}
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
            onClick={() => void handleRefresh()}
            disabled={state.kind === "loading"}
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Periksa ulang
          </Button>
        </div>
      </CardHeader>

      <CardContent className="space-y-4">
        {(state.kind === "unreachable" || state.kind === "degraded") && (
          <div className="rounded-md border border-warning/30 bg-warning/10 p-3 text-sm text-foreground">
            {state.detail}
          </div>
        )}

        <div className="grid gap-3 md:grid-cols-3">
          <div className="rounded-md border border-border bg-surface p-3.5">
            <div className="mb-2 flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
                <Database className="h-3.5 w-3.5" aria-hidden="true" />
                Database &amp; PostGIS
              </span>
              {checks?.database?.status === "ok" ? (
                <Badge variant="success">
                  <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                  OK
                </Badge>
              ) : (
                <Badge variant="secondary">
                  <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                  Belum tersedia
                </Badge>
              )}
            </div>
            <p className="text-xs text-foreground tabular-nums">
              {checks?.database?.postgis_version
                ? checks.database.postgis_version.split(" ")[0]
                : "Data belum tersedia"}
            </p>
            <p className="mt-1 text-xs text-muted-foreground">
              {checks?.database?.extensions?.length
                ? `Ekstensi: ${checks.database.extensions.join(", ")}`
                : "Menunggu koneksi PostGIS"}
            </p>
          </div>

          <div className="rounded-md border border-border bg-surface p-3.5">
            <div className="mb-2 flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
                <HardDrive className="h-3.5 w-3.5" aria-hidden="true" />
                Penyimpanan Raster
              </span>
              {checks?.storage?.status === "ok" ? (
                <Badge variant="success">
                  <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                  OK
                </Badge>
              ) : (
                <Badge variant="secondary">
                  <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                  Belum tersedia
                </Badge>
              )}
            </div>
            <p className="text-xs text-foreground">
              {checks?.storage?.backend
                ? `Backend: ${checks.storage.backend} (prototype)`
                : "Data belum tersedia"}
            </p>
            <p className="mt-1 truncate text-xs text-muted-foreground">
              {checks?.storage?.location ?? "Volume Docker storage_data"}
            </p>
          </div>

          <div className="rounded-md border border-border bg-surface p-3.5">
            <div className="mb-2 flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
                <MapPin className="h-3.5 w-3.5" aria-hidden="true" />
                Wilayah Aktif
              </span>
              {checks?.region?.status === "ok" ? (
                <Badge variant="success">
                  <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                  OK
                </Badge>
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
            <p className="mt-1 text-xs text-muted-foreground tabular-nums">
              {checks?.region
                ? `EPSG:${checks.region.metric_epsg} · ${checks.region.timezone}`
                : "Menunggu konfigurasi wilayah"}
            </p>
          </div>
        </div>

        {state.kind !== "loading" && (
          <p className="text-xs text-muted-foreground tabular-nums">
            Terakhir diperiksa: {state.checkedAt}
          </p>
        )}
      </CardContent>
    </Card>
  );
}
