"use client";

import Link from "next/link";
import { ArrowRight, ExternalLink, Flame, Map } from "lucide-react";

import { IndicatorCard } from "@/components/data-display/indicator-card";
import { SourceFootnote } from "@/components/data-display/source-footnote";
import { DataOriginBadge } from "@/components/feedback/data-origin-badge";
import { DataStateBoundary } from "@/components/feedback/data-state-boundary";
import { StatusBadge } from "@/components/feedback/status-badge";
import { PageHeader } from "@/components/layout/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ReadinessPanel } from "@/features/system/readiness-panel";
import { useOverview } from "@/lib/api/queries";
import { formatNumberId, formatWibDateTime } from "@/lib/format";

export function OverviewDashboard() {
  const { data, isLoading, isError, error, refetch } = useOverview();

  return (
    <div className="mx-auto max-w-7xl space-y-5 p-4 md:p-6">
      <PageHeader
        title="Overview — Kabupaten Karawang"
        description="Ringkasan status data, titik rawan genangan, paparan permukiman, dan konteks curah hujan DAS Citarum."
        badges={
          <>
            <Badge variant="default">Prototype P5</Badge>
            <Badge variant="outline" className="tabular-nums">
              EPSG:{data?.region.metric_epsg ?? 32748} · WIB
            </Badge>
            {data && (
              <StatusBadge
                status={data.freshness.status}
                className="tabular-nums"
                labelOverride={`${data.freshness.available_datasets}/${data.freshness.total_planned_datasets} dataset terimpor`}
              />
            )}
          </>
        }
        actions={
          <div className="flex items-center gap-2">
            <Button asChild size="sm" variant="outline">
              <Link href="/hotspots">
                <Flame className="h-4 w-4" aria-hidden="true" />
                Titik Rawan
              </Link>
            </Button>
            <Button asChild size="sm">
              <Link href="/map">
                <Map className="h-4 w-4" aria-hidden="true" />
                Buka Map Explorer
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </Button>
          </div>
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
                  <CardTitle>5 Desa Teratas (Permukiman &amp; Campuran)</CardTitle>
                  <div className="flex items-center gap-1.5">
                    {data.top_villages.status === "available" && (
                      <DataOriginBadge origin="modeled" prototypeSource />
                    )}
                    <StatusBadge status={data.top_villages.status} />
                  </div>
                </div>
                <CardDescription>
                  Peringkat transparan berbasis jumlah/luas titik rawan dan estimasi bangunan
                  terpapar (tanpa skor risiko komposit).
                </CardDescription>
              </CardHeader>
              <CardContent>
                {data.top_villages.status === "available" && data.top_villages.items.length > 0 ? (
                  <div className="space-y-3">
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs">
                        <thead className="border-b border-border text-[11px] text-muted-foreground">
                          <tr>
                            <th className="py-1.5 pr-2 font-medium">Desa / Kecamatan</th>
                            <th className="px-2 py-1.5 text-right font-medium">Titik Rawan</th>
                            <th className="px-2 py-1.5 text-right font-medium">Est. Bangunan</th>
                            <th className="px-2 py-1.5 text-right font-medium">Est. Penduduk</th>
                            <th className="py-1.5 pl-2 text-right font-medium">Peta</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border/70">
                          {data.top_villages.items.map((v) => (
                            <tr key={v.area_id} className="hover:bg-surface/40">
                              <td className="py-2 pr-2">
                                <div className="font-medium text-foreground">{v.village_name}</div>
                                <div className="text-[11px] text-muted-foreground">
                                  Kec. {v.district_name}
                                </div>
                              </td>
                              <td className="px-2 py-2 text-right tabular-nums">
                                <div className="font-medium text-foreground">
                                  {formatNumberId(v.hotspot_count, 0)}
                                </div>
                                {v.hotspot_area_ha != null && (
                                  <div className="text-[10px] text-muted-foreground">
                                    {formatNumberId(v.hotspot_area_ha, 1)} ha
                                  </div>
                                )}
                              </td>
                              <td className="px-2 py-2 text-right font-semibold text-foreground tabular-nums">
                                {v.exposed_buildings !== null
                                  ? formatNumberId(v.exposed_buildings, 0)
                                  : "—"}
                              </td>
                              <td className="px-2 py-2 text-right text-muted-foreground tabular-nums">
                                {v.exposed_population != null
                                  ? `${formatNumberId(v.exposed_population, 0)}`
                                  : "—"}
                              </td>
                              <td className="py-2 pl-2 text-right">
                                {v.bbox && (
                                  <Button
                                    asChild
                                    size="sm"
                                    variant="ghost"
                                    className="h-7 px-2 text-xs"
                                  >
                                    <Link
                                      href={`/map?bbox=${v.bbox.join(",")}&mode=3d&layers=karawang-admin-boundaries,karawang-inundation-hotspots,karawang-buildings-openbuildings`}
                                      aria-label={`Lihat Desa ${v.village_name} di Peta 3D`}
                                      title={`Terbang ke Desa ${v.village_name} di Peta 3D`}
                                    >
                                      <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                                    </Link>
                                  </Button>
                                )}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <div className="flex justify-end">
                      <Button asChild variant="outline" size="sm" className="h-7 text-xs">
                        <Link href="/hotspots?tab=ranking">
                          Lihat seluruh peringkat desa
                          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                        </Link>
                      </Button>
                    </div>
                  </div>
                ) : (
                  <DataStateBoundary
                    state="unavailable"
                    title="Peringkat desa belum tersedia"
                    description={data.top_villages.unavailable_reason ?? undefined}
                    requiredData="Batas desa (PD-01), titik rawan Sentinel-1 (PD-08), bangunan (PD-11), populasi (PD-12)."
                  />
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <div className="flex items-center justify-between gap-2">
                  <CardTitle>Antrean Review &amp; Verifikasi Analis</CardTitle>
                  <StatusBadge status={data.pending_reviews.status} />
                </div>
                <CardDescription>
                  Verifikasi titik rawan genangan oleh analyst/operator dengan catatan wajib di
                  audit log.
                </CardDescription>
              </CardHeader>
              <CardContent>
                {data.pending_reviews.status === "available" &&
                data.pending_reviews.count !== null ? (
                  <div className="space-y-4">
                    <div className="grid grid-cols-2 gap-3">
                      <div className="rounded-lg border border-border/80 bg-surface/50 p-3.5">
                        <div className="text-[11px] text-muted-foreground">
                          Prioritas Permukiman &amp; Campuran
                        </div>
                        <div className="mt-1 text-2xl font-semibold text-foreground tabular-nums">
                          {formatNumberId(data.pending_reviews.count, 0)}
                        </div>
                        <div className="mt-0.5 text-[11px] text-muted-foreground">
                          kandidat menunggu tinjauan
                        </div>
                      </div>
                      <div className="rounded-lg border border-border/80 bg-surface/50 p-3.5">
                        <div className="text-[11px] text-muted-foreground">
                          Total Termasuk Sawah
                        </div>
                        <div className="mt-1 text-2xl font-semibold text-muted-foreground tabular-nums">
                          {data.pending_reviews.total_including_cropland != null
                            ? formatNumberId(data.pending_reviews.total_including_cropland, 0)
                            : "—"}
                        </div>
                        <div className="mt-0.5 text-[11px] text-muted-foreground">
                          seluruh poligon dalam Karawang
                        </div>
                      </div>
                    </div>

                    <p className="text-xs leading-relaxed text-muted-foreground">
                      Kandidat dari arsip Sentinel-1 berstatus{" "}
                      <strong className="text-foreground">Terindikasi Satelit (E1)</strong> sampai
                      diverifikasi oleh analis atau ditautkan dengan laporan kejadian presisi (E2).
                    </p>

                    <div className="flex flex-wrap gap-2">
                      <Button asChild size="sm" className="h-8 text-xs">
                        <Link href="/hotspots">
                          Buka Antrean Review
                          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                        </Link>
                      </Button>
                      <Button asChild size="sm" variant="outline" className="h-8 text-xs">
                        <Link href="/rainfall">Buka Grafik Curah Hujan</Link>
                      </Button>
                    </div>
                  </div>
                ) : (
                  <DataStateBoundary
                    state="unavailable"
                    title="Belum ada item menunggu review"
                    description={data.pending_reviews.unavailable_reason ?? undefined}
                    requiredData="Ekstraksi kandidat titik rawan genangan (PD-08) & autentikasi minimal (P2)."
                  />
                )}
              </CardContent>
            </Card>
          </section>
        </>
      ) : null}

      <ReadinessPanel />
    </div>
  );
}
