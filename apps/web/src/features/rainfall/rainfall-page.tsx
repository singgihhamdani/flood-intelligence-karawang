"use client";

import Link from "next/link";
import { useState } from "react";
import { AlertTriangle, CloudRain, ExternalLink, Layers } from "lucide-react";

import { SourceFootnote } from "@/components/data-display/source-footnote";
import { DataOriginBadge } from "@/components/feedback/data-origin-badge";
import { DataStateBoundary } from "@/components/feedback/data-state-boundary";
import { PageHeader } from "@/components/layout/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { RainfallChart } from "@/features/rainfall/rainfall-chart";
import { WeatherForecastPanel } from "@/features/rainfall/weather-forecast-panel";
import { useRainfallCompare, useRainfallTimeseries, useRainfallZones } from "@/lib/api/queries";
import { formatNumberId } from "@/lib/format";

const ROLE_BADGE_COLORS: Record<string, string> = {
  upstream: "#4F46E5",
  reservoir_zone: "#D97706",
  downstream: "#2563EB",
  local: "#0D9488",
};

const PRESET_WINDOWS: Array<{ label: string; days: number }> = [
  { label: "30 Hari", days: 30 },
  { label: "90 Hari", days: 90 },
  { label: "180 Hari", days: 180 },
  { label: "1 Tahun", days: 365 },
  { label: "3 Tahun", days: 1095 },
  { label: "Arsip Penuh (2017+)", days: 4000 },
];

export function RainfallPageClient() {
  const {
    data: zonesData,
    isLoading: zonesLoading,
    isError: zonesError,
    refetch: refetchZones,
  } = useRainfallZones();

  const [zoneKind, setZoneKind] = useState<"hydrological_unit" | "administrative_area">(
    "hydrological_unit",
  );
  const [selectedZoneId, setSelectedZoneId] = useState<string | null>(null);
  const [windowDays, setWindowDays] = useState<number>(90);
  const [customStart, setCustomStart] = useState<string>("");
  const [customEnd, setCustomEnd] = useState<string>("");

  const [show3d, setShow3d] = useState(false);
  const [show7d, setShow7d] = useState(true);
  const [show30d, setShow30d] = useState(true);

  // Derive effective zone cleanly without setState-in-effect
  const defaultSubbasin =
    zonesData?.subbasins.find((z) => z.role === "downstream") ?? zonesData?.subbasins[0] ?? null;
  const effectiveZoneKind: "hydrological_unit" | "administrative_area" =
    selectedZoneId !== null
      ? zoneKind
      : defaultSubbasin
        ? "hydrological_unit"
        : "administrative_area";
  const effectiveZoneId =
    selectedZoneId ?? defaultSubbasin?.zone_id ?? zonesData?.districts[0]?.zone_id ?? null;

  const useCustomRange = Boolean(customStart && customEnd && customStart <= customEnd);
  const invalidCustomRange = Boolean(customStart && customEnd && customStart > customEnd);

  const {
    data: tsData,
    isLoading: tsLoading,
    isError: tsError,
    refetch: refetchTs,
  } = useRainfallTimeseries({
    zone_kind: effectiveZoneKind,
    zone_id: effectiveZoneId,
    start_date: useCustomRange ? customStart : undefined,
    end_date: useCustomRange ? customEnd : undefined,
    days: windowDays,
  });

  const { data: compareData } = useRainfallCompare({
    start_date: useCustomRange ? customStart : undefined,
    end_date: useCustomRange ? customEnd : undefined,
    days: windowDays,
  });

  const activeList =
    effectiveZoneKind === "hydrological_unit"
      ? (zonesData?.subbasins ?? [])
      : (zonesData?.districts ?? []);

  const handleZoneKindSwitch = (nextKind: "hydrological_unit" | "administrative_area") => {
    setZoneKind(nextKind);
    const list =
      nextKind === "hydrological_unit"
        ? (zonesData?.subbasins ?? [])
        : (zonesData?.districts ?? []);
    if (list[0]) {
      setSelectedZoneId(list[0].zone_id);
    }
  };

  return (
    <div className="mx-auto max-w-7xl space-y-4 p-4 md:p-6">
      <PageHeader
        title="Curah Hujan — DAS Citarum & Kabupaten Karawang"
        description="Estimasi curah hujan harian satelit CHIRPS V3 (±5,5 km, hari UTC) dengan akumulasi kalender 3, 7, dan 30 hari per sub-DAS serta kecamatan."
        badges={
          <>
            <DataOriginBadge origin="satellite_estimate" />
            {zonesData?.archive_start && zonesData?.archive_end && (
              <Badge variant="outline" className="tabular-nums">
                Arsip {zonesData.archive_start} s.d. {zonesData.archive_end}
              </Badge>
            )}
          </>
        }
        actions={
          <Button asChild size="sm" variant="outline">
            <Link href="/map?layers=karawang-admin-boundaries,citarum-hydrological-units,karawang-rainfall-chirps">
              Lihat di Map Explorer
              <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </Button>
        }
      />

      {/* Real-time 7-Day Weather & Rainfall Forecast (Official BMKG + Open-Meteo) */}
      <WeatherForecastPanel />

      {/* Reservoir Moderation Notice */}
      <div className="flex items-start gap-2.5 rounded-lg border border-warning/40 bg-warning/5 px-3.5 py-2.5 text-xs text-foreground">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warning" aria-hidden="true" />
        <p className="leading-relaxed">
          <strong className="font-semibold">Keterbatasan Hidrologis Hulu–Hilir: </strong>
          {zonesData?.reservoir_notice ??
            "CHIRPS adalah estimasi berbasis satelit (bukan penakar hujan BMKG). Hujan di hulu DAS Citarum dimoderasi kaskade waduk Saguling–Cirata–Jatiluhur sehingga tidak berbanding lurus langsung dengan genangan hilir di Karawang."}
        </p>
      </div>

      {zonesLoading ? (
        <DataStateBoundary state="loading" title="Memuat daftar sub-DAS dan kecamatan..." />
      ) : zonesError ? (
        <DataStateBoundary
          state="error"
          title="Gagal memuat data curah hujan"
          onRetry={() => void refetchZones()}
        />
      ) : (zonesData?.subbasins.length ?? 0) === 0 && (zonesData?.districts.length ?? 0) === 0 ? (
        <DataStateBoundary
          state="unavailable"
          title="Data curah hujan belum tersedia"
          description="Belum ada observasi zonal CHIRPS yang diimpor ke database platform."
          requiredData="Hasil Notebook N3 (CHIRPS harian per sub-DAS & kecamatan, PD-05) melalui CLI import-rainfall."
        />
      ) : (
        <div className="grid gap-4 lg:grid-cols-12 lg:items-start">
          {/* Left Zone Picker */}
          <Card className="flex flex-col lg:sticky lg:top-4 lg:col-span-4">
            <CardHeader className="pb-3">
              <CardTitle className="text-sm">Pilih Zona Pengamatan</CardTitle>
              <div className="mt-2 grid grid-cols-2 gap-1 rounded-md bg-surface p-1">
                <button
                  type="button"
                  aria-pressed={zoneKind === "hydrological_unit"}
                  onClick={() => handleZoneKindSwitch("hydrological_unit")}
                  className={`cursor-pointer rounded px-2 py-1 text-xs font-medium tabular-nums transition-colors ${
                    zoneKind === "hydrological_unit"
                      ? "bg-background text-foreground shadow-xs"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  Sub-DAS ({zonesData?.subbasins.length ?? 0})
                </button>
                <button
                  type="button"
                  aria-pressed={zoneKind === "administrative_area"}
                  onClick={() => handleZoneKindSwitch("administrative_area")}
                  className={`cursor-pointer rounded px-2 py-1 text-xs font-medium tabular-nums transition-colors ${
                    zoneKind === "administrative_area"
                      ? "bg-background text-foreground shadow-xs"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  Kecamatan ({zonesData?.districts.length ?? 0})
                </button>
              </div>
            </CardHeader>

            <CardContent className="max-h-[540px] space-y-1.5 overflow-y-auto pb-4 pt-0 lg:max-h-[700px]">
              {activeList.map((z) => {
                const selected = z.zone_id === effectiveZoneId;
                const roleColor = ROLE_BADGE_COLORS[z.role ?? ""] ?? "#64748B";
                return (
                  <button
                    key={z.zone_id}
                    type="button"
                    aria-pressed={selected}
                    onClick={() => setSelectedZoneId(z.zone_id)}
                    className={`w-full cursor-pointer rounded-md border p-2.5 text-left transition-colors ${
                      selected
                        ? "border-primary bg-primary/[0.05] ring-1 ring-primary/25"
                        : "border-border/70 bg-background hover:bg-surface/60"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="truncate text-xs font-semibold text-foreground">
                          {z.zone_name}
                        </div>
                        {z.role_label && (
                          <div className="mt-0.5 flex items-center gap-1.5 text-[10px] text-muted-foreground">
                            <span
                              className="inline-block h-2 w-2 rounded-full"
                              style={{ backgroundColor: roleColor }}
                            />
                            <span>{z.role_label}</span>
                          </div>
                        )}
                      </div>
                      <div className="shrink-0 text-right tabular-nums">
                        <div className="text-xs font-semibold text-foreground">
                          {z.rolling_7d_mm !== null
                            ? `${formatNumberId(z.rolling_7d_mm, 1)} mm`
                            : "—"}
                        </div>
                        <div className="text-[10px] text-muted-foreground">7 hari terakhir</div>
                      </div>
                    </div>
                  </button>
                );
              })}
            </CardContent>
          </Card>

          {/* Right Chart & Comparison */}
          <div className="space-y-4 lg:col-span-8">
            <Card>
              <CardHeader className="pb-3">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <CardTitle className="flex items-center gap-2 text-base">
                      <CloudRain className="h-4 w-4 text-primary" aria-hidden="true" />
                      {tsData?.zone_name ?? "Memuat seri waktu..."}
                    </CardTitle>
                    <CardDescription>
                      {tsData?.role_label ? `${tsData.role_label} · ` : ""}Rata-rata zonal harian
                      (UTC) dengan jendela kalender 3, 7, dan 30 hari.
                    </CardDescription>
                  </div>
                  <DataOriginBadge origin="satellite_estimate" />
                </div>

                {/* Window Presets + Custom Dates */}
                <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1">
                    {PRESET_WINDOWS.map((p) => (
                      <Button
                        key={p.days}
                        type="button"
                        size="sm"
                        aria-pressed={!useCustomRange && windowDays === p.days}
                        variant={!useCustomRange && windowDays === p.days ? "default" : "outline"}
                        className="h-7 px-2.5 text-[11px]"
                        onClick={() => {
                          setCustomStart("");
                          setCustomEnd("");
                          setWindowDays(p.days);
                        }}
                      >
                        {p.label}
                      </Button>
                    ))}
                  </div>

                  <div className="flex items-center gap-1.5 text-[11px]">
                    <input
                      type="date"
                      aria-label="Tanggal mulai"
                      value={customStart}
                      onChange={(e) => setCustomStart(e.target.value)}
                      className="h-7 rounded border border-border bg-background px-2 text-[11px]"
                    />
                    <span className="text-muted-foreground">s.d.</span>
                    <input
                      type="date"
                      aria-label="Tanggal selesai"
                      value={customEnd}
                      onChange={(e) => setCustomEnd(e.target.value)}
                      className="h-7 rounded border border-border bg-background px-2 text-[11px]"
                    />
                  </div>
                </div>

                {invalidCustomRange && (
                  <p role="alert" className="mt-1.5 text-[11px] text-danger">
                    Tanggal mulai harus lebih awal atau sama dengan tanggal selesai.
                  </p>
                )}

                {/* Rolling Line Toggles */}
                <div className="mt-2 flex flex-wrap items-center gap-3 text-[11px]">
                  <label className="inline-flex cursor-pointer items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={show3d}
                      onChange={(e) => setShow3d(e.target.checked)}
                    />
                    <span className="inline-block h-0.5 w-3 bg-sky-600" />
                    Akumulasi 3 hari
                  </label>
                  <label className="inline-flex cursor-pointer items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={show7d}
                      onChange={(e) => setShow7d(e.target.checked)}
                    />
                    <span className="inline-block h-0.5 w-3 bg-amber-600" />
                    Akumulasi 7 hari
                  </label>
                  <label className="inline-flex cursor-pointer items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={show30d}
                      onChange={(e) => setShow30d(e.target.checked)}
                    />
                    <span className="inline-block h-0.5 w-3 border-t-2 border-dashed border-indigo-600" />
                    Akumulasi 30 hari
                  </label>
                </div>
              </CardHeader>

              <CardContent className="space-y-4">
                {tsLoading ? (
                  <DataStateBoundary state="loading" title="Memuat grafik curah hujan..." />
                ) : tsError || !tsData ? (
                  <DataStateBoundary
                    state="error"
                    title="Gagal memuat seri waktu curah hujan"
                    onRetry={() => void refetchTs()}
                  />
                ) : (
                  <>
                    {/* Period Summary Stats */}
                    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                      <div className="rounded-md bg-surface/60 p-2.5">
                        <div className="text-[10px] text-muted-foreground">Total Periode</div>
                        <div className="text-sm font-semibold text-foreground tabular-nums">
                          {formatNumberId(tsData.stats.total_mm, 1)} mm
                        </div>
                        <div className="text-[10px] text-muted-foreground tabular-nums">
                          {tsData.stats.days_count} hari
                        </div>
                      </div>
                      <div className="rounded-md bg-surface/60 p-2.5">
                        <div className="text-[10px] text-muted-foreground">Puncak Harian</div>
                        <div className="text-sm font-semibold text-foreground tabular-nums">
                          {formatNumberId(tsData.stats.max_daily_mm, 1)} mm
                        </div>
                        <div className="text-[10px] text-muted-foreground tabular-nums">
                          {tsData.stats.max_daily_date ?? "—"}
                        </div>
                      </div>
                      <div className="rounded-md bg-surface/60 p-2.5">
                        <div className="text-[10px] text-muted-foreground">
                          Hari Hujan (&gt;=1 mm)
                        </div>
                        <div className="text-sm font-semibold text-foreground tabular-nums">
                          {tsData.stats.rainy_days_ge_1mm} hari
                        </div>
                        <div className="text-[10px] text-muted-foreground tabular-nums">
                          Rata-rata {formatNumberId(tsData.stats.mean_daily_mm, 1)} mm/hari
                        </div>
                      </div>
                      <div className="rounded-md bg-surface/60 p-2.5">
                        <div className="text-[10px] text-muted-foreground">
                          Hujan Lebat (&gt;=50 mm)
                        </div>
                        <div className="text-sm font-semibold text-foreground tabular-nums">
                          {tsData.stats.heavy_rain_days_ge_50mm} hari
                        </div>
                        <div className="text-[10px] text-muted-foreground">
                          Ambang deskriptif harian
                        </div>
                      </div>
                    </div>

                    <RainfallChart
                      series={tsData.series}
                      showRolling3d={show3d}
                      showRolling7d={show7d}
                      showRolling30d={show30d}
                    />
                  </>
                )}
              </CardContent>
            </Card>

            {/* Upstream vs Reservoir vs Downstream vs Local Comparison */}
            {compareData && compareData.groups.length > 0 && (
              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="flex items-center gap-2 text-sm">
                    <Layers className="h-4 w-4 text-primary" aria-hidden="true" />
                    Perbandingan Hulu vs Zona Waduk vs Hilir vs DAS Lokal
                  </CardTitle>
                  <CardDescription className="tabular-nums">
                    Ringkasan akumulasi periode {compareData.start_date} s.d. {compareData.end_date}{" "}
                    (UTC) untuk konteks hidrologis lintas sub-DAS.
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
                    {compareData.groups.map((grp) => {
                      const color = ROLE_BADGE_COLORS[grp.role] ?? "#64748B";
                      return (
                        <div
                          key={grp.role}
                          className="rounded-md border border-border/80 bg-surface/40 p-3"
                        >
                          <div className="flex items-center gap-1.5 text-[11px] font-semibold text-foreground">
                            <span
                              className="inline-block h-2.5 w-2.5 shrink-0 rounded-full"
                              style={{ backgroundColor: color }}
                            />
                            <span className="truncate">{grp.role_label}</span>
                          </div>
                          <div className="mt-1.5 text-lg font-semibold text-foreground tabular-nums">
                            {formatNumberId(grp.total_mm, 1)}{" "}
                            <span className="text-xs font-normal text-muted-foreground">mm</span>
                          </div>
                          <div className="mt-0.5 text-[11px] text-muted-foreground tabular-nums">
                            Puncak harian: {formatNumberId(grp.max_daily_mm, 1)} mm ·{" "}
                            {grp.zone_count} sub-DAS
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </CardContent>
              </Card>
            )}
          </div>
        </div>
      )}

      <SourceFootnote
        source="UCSB Climate Hazards Center: CHIRPS V3 Daily SAT (D-04) dipetakan ke HydroBASINS L8 (D-02) & batas kecamatan resmi Pemda Karawang (D-01)."
        period={
          zonesData?.archive_start && zonesData?.archive_end
            ? `${zonesData.archive_start} s.d. ${zonesData.archive_end} (UTC)`
            : "Arsip penuh 2017+"
        }
        limitations="Resolusi ±5,5 km tidak menangkap variasi hujan ekstrem lokal antar-desa dan tidak dapat menggantikan observasi pos hujan BMKG atau data debit/muka air BBWS/PJT II."
      />
    </div>
  );
}
