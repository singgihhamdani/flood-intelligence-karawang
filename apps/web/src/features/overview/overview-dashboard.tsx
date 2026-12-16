"use client";

import Link from "next/link";
import { ArrowRight, Map } from "lucide-react";

import { IndicatorCard } from "@/components/data-display/indicator-card";
import { SourceFootnote } from "@/components/data-display/source-footnote";
import { DataStateBoundary } from "@/components/feedback/data-state-boundary";
import { StatusBadge } from "@/components/feedback/status-badge";
import { PageHeader } from "@/components/layout/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ReadinessPanel } from "@/features/system/readiness-panel";
import { useOverview } from "@/lib/api/queries";
import { formatWibDateTime } from "@/lib/format";

export function OverviewDashboard() {
  const { data, isLoading, isError, error, refetch } = useOverview();

  return (
    <div className="mx-auto max-w-7xl space-y-5 p-4 md:p-6">
      <PageHeader
        title="Overview — Kabupaten Karawang"
        description="Ringkasan status data, titik rawan genangan, paparan permukiman, dan konteks curah hujan DAS Citarum."
        badges={
          <>
            <Badge variant="default">Prototype P1</Badge>
            <Badge variant="outline" className="tabular-nums">
              EPSG:{data?.region.metric_epsg ?? 32748} · WIB
            </Badge>
            {data && (
              <StatusBadge
                status={data.freshness.status}
                labelOverride={`${data.freshness.available_datasets}/${data.freshness.total_planned_datasets} dataset terimpor`}
              />
            )}
          </>
        }
        actions={
          <Button asChild size="sm">
            <Link href="/map">
              <Map className="h-4 w-4" aria-hidden="true" />
              Buka Map Explorer
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </Button>
        }
      />

      {isLoading ? (
        <DataStateBoundary state="loading" title="Memuat ringkasan dashboard..." />
      ) : isError ? (
        <DataStateBoundary
          state="error"
          title="Gagal memuat /api/v1/overview"
          description={error instanceof Error ? error.message : "API tidak dapat dihubungi."}
          onRetry={() => void refetch()}
        />
      ) : data ? (
        <>
          <SourceFootnote
            source={data.freshness.note}
            period={`Pembaruan terakhir: ${formatWibDateTime(data.freshness.last_updated_at)}`}
            limitations={data.prototype_notice}
          />

          <section aria-label="Indikator utama">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
              {data.indicators.map((ind) => (
                <IndicatorCard
                  key={ind.key}
                  label={ind.label}
                  status={ind.status}
                  value={ind.value}
                  unit={ind.unit}
                  period={ind.period}
                  source={ind.source}
                  dataOrigin={ind.data_origin}
                  prototypeSource={ind.prototype_source}
                  updatedAt={ind.updated_at}
                  unavailableReason={ind.unavailable_reason}
                />
              ))}
            </div>
          </section>

          <section className="grid gap-4 lg:grid-cols-2" aria-label="Peringkat desa dan review">
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between gap-2">
                  <CardTitle>5 Desa Prioritas (Titik Rawan &amp; Paparan)</CardTitle>
                  <StatusBadge status={data.top_villages.status} />
                </div>
                <CardDescription>
                  Peringkat transparan berbasis jumlah/luas titik rawan dan estimasi paparan.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <DataStateBoundary
                  state={data.top_villages.status === "available" ? "ready" : "unavailable"}
                  title="Peringkat desa belum tersedia"
                  description={data.top_villages.unavailable_reason ?? undefined}
                  requiredData="Batas desa (PD-01), titik rawan Sentinel-1 (PD-08), bangunan (PD-11), populasi (PD-12)."
                />
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <div className="flex items-center justify-between gap-2">
                  <CardTitle>Antrean Review &amp; Aktivitas Data</CardTitle>
                  <StatusBadge status={data.pending_reviews.status} />
                </div>
                <CardDescription>
                  Verifikasi titik rawan genangan oleh analyst/operator dengan catatan audit.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <DataStateBoundary
                  state={data.pending_reviews.status === "available" ? "ready" : "unavailable"}
                  title="Belum ada item menunggu review"
                  description={data.pending_reviews.unavailable_reason ?? undefined}
                  requiredData="Ekstraksi kandidat titik rawan genangan (PD-08) & autentikasi minimal (P2)."
                />
              </CardContent>
            </Card>
          </section>
        </>
      ) : null}

      <ReadinessPanel />
    </div>
  );
}
