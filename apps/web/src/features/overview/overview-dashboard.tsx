"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, ArrowUpRight, Map } from "lucide-react";

import { IndicatorCard } from "@/components/data-display/indicator-card";
import { SourceFootnote } from "@/components/data-display/source-footnote";
import { DataOriginBadge } from "@/components/feedback/data-origin-badge";
import { DataStateBoundary } from "@/components/feedback/data-state-boundary";
import { StatusBadge } from "@/components/feedback/status-badge";
import { PageHeader } from "@/components/layout/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { OverviewWeatherCard } from "@/features/overview/overview-weather-card";
import { ReadinessPanel } from "@/features/system/readiness-panel";
import { useOverview } from "@/lib/api/queries";
import { formatNumberId, formatWibDateTime } from "@/lib/format";

const INDICATOR_LINKS: Record<string, { href: string; actionLabel?: string }> = {
  hotspots_confirmed: { href: "/hotspots" },
  hotspots_satellite_indicated: { href: "/hotspots" },
  exposure_buildings: { href: "/hotspots?tab=ranking" },
  rainfall_subbasin_latest: { href: "/rainfall" },
  flood_events_verified: { href: "/hotspots?tab=events", actionLabel: "Catat kejadian manual" },
};

const MAP_3D_LAYERS =
  "karawang-admin-boundaries,karawang-inundation-hotspots,karawang-buildings-openbuildings,karawang-flood-events";

export function OverviewDashboard() {
  const router = useRouter();
  const { data, isLoading, isError, error, refetch } = useOverview();

  const pendingCount = data?.pending_reviews.count ?? 0;
  const totalIncludingCropland = data?.pending_reviews.total_including_cropland ?? 0;
  const croplandSeparated = Math.max(0, totalIncludingCropland - pendingCount);
  const prioritySharePct =
    totalIncludingCropland > 0
      ? Math.min(100, Math.round((pendingCount / totalIncludingCropland) * 100))
      : 0;

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-4 md:px-6 md:py-6">
      <PageHeader
        title="Ringkasan Kabupaten Karawang"
        description="Status data aktif, titik rawan genangan 10 m, paparan permukiman, kejadian banjir BPBD, dan curah hujan DAS Citarum."
        badges={
          <span className="inline-flex items-center text-[11px] font-semibold uppercase tracking-wider text-primary">
            v1-candidate
          </span>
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
          <section aria-label="Indikator utama">
            <div className="grid gap-3.5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
              {data.indicators.map((ind) => {
                const linkMeta = INDICATOR_LINKS[ind.key];
                return (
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
                    href={linkMeta?.href}
                    actionLabel={linkMeta?.actionLabel}
                  />
                );
              })}
            </div>
          </section>

          <OverviewWeatherCard />

          <section className="grid gap-5 lg:grid-cols-12" aria-label="Peringkat desa dan review">
            <Card className="flex flex-col lg:col-span-7">
              <CardHeader className="pb-3">
                <div className="flex items-start justify-between gap-3">
                  <div className="space-y-1">
                    <CardTitle>5 Desa Teratas (Permukiman &amp; Campuran)</CardTitle>
                    <CardDescription>
                      Peringkat transparan berbasis bukti satelit (E1), laporan BPBD (E2), dan
                      estimasi bangunan terpapar tanpa skor risiko komposit.
                    </CardDescription>
                  </div>
                  {data.top_villages.status !== "available" && (
                    <StatusBadge status={data.top_villages.status} />
                  )}
                </div>
              </CardHeader>

              <CardContent className="flex flex-1 flex-col">
                {data.top_villages.status === "available" && data.top_villages.items.length > 0 ? (
                  <>
                    <div className="overflow-x-auto -mx-1 px-1">
                      <table className="w-full text-left text-xs">
                        <thead className="border-b border-border/80 text-[11px] text-muted-foreground">
                          <tr>
                            <th className="py-2 pr-3 font-medium">Desa / Kecamatan</th>
                            <th className="px-2.5 py-2 text-right font-medium whitespace-nowrap">
                              Titik Rawan
                            </th>
                            <th
                              className="px-2.5 py-2 text-right font-medium whitespace-nowrap underline decoration-dotted underline-offset-2"
                              title="Bukti E2: jumlah catatan kejadian banjir historis BPBD yang terverifikasi di desa ini."
                            >
                              Kejadian E2
                            </th>
                            <th className="px-2.5 py-2 text-right font-medium whitespace-nowrap">
                              Est. Bangunan
                            </th>
                            <th className="px-2.5 py-2 text-right font-medium whitespace-nowrap">
                              Est. Penduduk
                            </th>
                            <th className="py-2 pl-2 text-right font-medium whitespace-nowrap">
                              Peta
                            </th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border/60">
                          {data.top_villages.items.map((v) => {
                            const mapHref = v.bbox
                              ? `/map?bbox=${v.bbox.join(",")}&mode=3d&layers=${MAP_3D_LAYERS}&focusLayer=karawang-admin-boundaries&focusId=${encodeURIComponent(v.area_id)}`
                              : null;
                            return (
                              <tr
                                key={v.area_id}
                                onClick={mapHref ? () => router.push(mapHref) : undefined}
                                className={
                                  mapHref
                                    ? "group cursor-pointer transition-colors hover:bg-surface/85"
                                    : "hover:bg-surface/60"
                                }
                              >
                                <td className="py-2.5 pr-3">
                                  <div className="font-medium text-foreground transition-colors group-hover:text-primary">
                                    {v.village_name}
                                  </div>
                                  <div className="text-[11px] text-muted-foreground">
                                    Kec. {v.district_name}
                                  </div>
                                </td>
                                <td className="px-2.5 py-2.5 text-right tabular-nums">
                                  <div className="font-medium text-foreground">
                                    {formatNumberId(v.hotspot_count, 0)}
                                  </div>
                                  {v.hotspot_area_ha != null && (
                                    <div className="text-[10px] text-muted-foreground">
                                      {formatNumberId(v.hotspot_area_ha, 1)} ha
                                    </div>
                                  )}
                                </td>
                                <td className="px-2.5 py-2.5 text-right tabular-nums">
                                  <span
                                    className={
                                      (v.verified_event_count ?? 0) > 0
                                        ? "font-medium text-foreground"
                                        : "text-muted-foreground"
                                    }
                                  >
                                    {formatNumberId(v.verified_event_count ?? 0, 0)}
                                  </span>
                                </td>
                                <td className="px-2.5 py-2.5 text-right font-semibold text-foreground tabular-nums">
                                  {v.exposed_buildings !== null
                                    ? formatNumberId(v.exposed_buildings, 0)
                                    : "-"}
                                </td>
                                <td className="px-2.5 py-2.5 text-right text-muted-foreground tabular-nums">
                                  {v.exposed_population != null
                                    ? formatNumberId(v.exposed_population, 0)
                                    : "-"}
                                </td>
                                <td className="py-2.5 pl-2 text-right">
                                  {mapHref && (
                                    <Link
                                      href={mapHref}
                                      onClick={(e) => e.stopPropagation()}
                                      aria-label={`Lihat Desa ${v.village_name} di Peta 3D`}
                                      title={`Terbang ke Desa ${v.village_name} di Peta 3D`}
                                      className="inline-flex h-7 items-center gap-1 rounded-md px-2 text-[11px] font-medium text-muted-foreground transition-colors hover:bg-primary/10 hover:text-primary group-hover:bg-primary/[0.08] group-hover:text-primary"
                                    >
                                      <span>3D</span>
                                      <ArrowUpRight className="h-3 w-3" aria-hidden="true" />
                                    </Link>
                                  )}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>

                    <div className="mt-auto flex flex-wrap items-center justify-between gap-2 border-t border-border/60 pt-3">
                      <DataOriginBadge origin="modeled" prototypeSource variant="quiet" />
                      <Link
                        href="/hotspots?tab=ranking"
                        className="inline-flex items-center gap-1 text-xs font-medium text-primary underline-offset-4 hover:underline"
                      >
                        Lihat seluruh peringkat desa
                        <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                      </Link>
                    </div>
                  </>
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

            <Card className="flex flex-col lg:col-span-5">
              <CardHeader className="pb-3">
                <div className="flex items-start justify-between gap-3">
                  <div className="space-y-1">
                    <CardTitle>Antrean Review &amp; Verifikasi Analis</CardTitle>
                    <CardDescription>
                      Verifikasi titik rawan genangan oleh analyst/operator dengan catatan wajib di
                      audit log.
                    </CardDescription>
                  </div>
                  {data.pending_reviews.status !== "available" && (
                    <StatusBadge status={data.pending_reviews.status} />
                  )}
                </div>
              </CardHeader>

              <CardContent className="flex flex-1 flex-col">
                {data.pending_reviews.status === "available" &&
                data.pending_reviews.count !== null ? (
                  <div className="flex flex-1 flex-col space-y-4">
                    <div className="grid grid-cols-2 gap-3">
                      <div className="rounded-lg bg-surface p-4">
                        <div className="text-[11px] font-medium text-muted-foreground">
                          Prioritas Permukiman
                        </div>
                        <div className="mt-1.5 text-[28px] font-semibold leading-none tracking-tight text-foreground tabular-nums">
                          {formatNumberId(data.pending_reviews.count, 0)}
                        </div>
                        <div className="mt-1.5 text-[11px] text-muted-foreground">
                          kandidat menunggu tinjauan
                        </div>
                      </div>
                      <div className="rounded-lg bg-surface p-4">
                        <div className="text-[11px] font-medium text-muted-foreground">
                          Total Termasuk Sawah
                        </div>
                        <div className="mt-1.5 text-[28px] font-semibold leading-none tracking-tight text-muted-foreground tabular-nums">
                          {data.pending_reviews.total_including_cropland != null
                            ? formatNumberId(data.pending_reviews.total_including_cropland, 0)
                            : "—"}
                        </div>
                        <div className="mt-1.5 text-[11px] text-muted-foreground">
                          seluruh poligon di Karawang
                        </div>
                      </div>
                    </div>

                    {totalIncludingCropland > 0 && (
                      <div className="space-y-1.5">
                        <div
                          className="h-2 w-full overflow-hidden rounded-full bg-surface"
                          role="img"
                          aria-label={`${prioritySharePct}% kandidat berada di permukiman dan campuran, sisanya ${100 - prioritySharePct}% dipisahkan sebagai sawah/lainnya`}
                        >
                          <div
                            className="h-full rounded-full bg-primary transition-all duration-300"
                            style={{ width: `${prioritySharePct}%` }}
                          />
                        </div>
                        <div className="flex items-center justify-between text-[11px] text-muted-foreground tabular-nums">
                          <span className="inline-flex items-center gap-1.5">
                            <span className="h-2 w-2 rounded-full bg-primary" aria-hidden="true" />
                            Permukiman &amp; campuran ({prioritySharePct}%)
                          </span>
                          <span>{formatNumberId(croplandSeparated, 0)} sawah dipisahkan</span>
                        </div>
                      </div>
                    )}

                    <p className="text-xs leading-relaxed text-muted-foreground">
                      Kandidat dari arsip Sentinel-1 berstatus{" "}
                      <strong className="font-medium text-foreground">
                        Terindikasi Satelit (E1)
                      </strong>{" "}
                      sampai diverifikasi analis atau ditautkan dengan laporan kejadian presisi
                      (E2).
                    </p>

                    <div className="mt-auto flex flex-wrap gap-2 border-t border-border/60 pt-3">
                      <Button asChild size="sm" className="h-8 text-xs">
                        <Link href="/hotspots">
                          Buka Antrean Review
                          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                        </Link>
                      </Button>
                      <Button asChild size="sm" variant="outline" className="h-8 text-xs">
                        <Link href="/rainfall">Grafik Curah Hujan</Link>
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

          <SourceFootnote
            variant="quiet"
            source={data.freshness.note}
            period={`Pembaruan terakhir: ${formatWibDateTime(data.freshness.last_updated_at)}`}
            limitations={data.prototype_notice}
          />
        </>
      ) : null}

      <ReadinessPanel />
    </div>
  );
}
