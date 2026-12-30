"use client";

import Link from "next/link";
import { useState } from "react";
import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  Clock,
  Compass,
  ExternalLink,
  History,
  Info,
  MapPin,
  Satellite,
  ShieldCheck,
  Users,
} from "lucide-react";

import { DataOriginBadge } from "@/components/feedback/data-origin-badge";
import { DataStateBoundary } from "@/components/feedback/data-state-boundary";
import { StatusBadge } from "@/components/feedback/status-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ApiProblemError } from "@/lib/api/client";
import { useCreateHotspotReview, useCurrentUser, useHotspotDetail } from "@/lib/api/queries";
import {
  formatEventDateByPrecision,
  formatNumberId,
  formatWibDate,
  formatWibDateTime,
} from "@/lib/format";

const LAND_CONTEXT_LABEL: Record<string, string> = {
  settlement: "Permukiman / Terbangun",
  cropland: "Sawah / Pertanian",
  aquaculture: "Tambak / Pesisir",
  mixed: "Campuran",
  other: "Tutupan Lahan Lain",
};

const FLAG_LABEL: Record<string, string> = {
  cropland_seasonal_flooding_possible: "Potensi genangan irigasi sawah musiman",
  aquaculture_coastal_confounder: "Dekat tambak / perairan pesisir",
  urban_low_reliability: "Kawasan padat (sensitivitas radar terbatas)",
  high_ground_check_roof_or_pond: "HAND > 10 m & jauh sungai (cek atap datar/kolam)",
  few_observations: "Jumlah observasi Sentinel-1 terbatas (< 30)",
  steep_slope_anomaly: "Lereng cukup curam (> 8°)",
};

const FACILITY_TYPE_LABEL: Record<string, string> = {
  school: "Sekolah",
  hospital: "Rumah Sakit",
  puskesmas: "Puskesmas",
  clinic: "Klinik",
  fire_station: "Pemadam Kebakaran",
  police: "Polisi",
  government_office: "Kantor Pemerintahan",
  evacuation_site: "Lokasi Evakuasi",
  other: "Lainnya",
};

const REVIEW_OPTIONS: Array<{
  value: "under_review" | "confirmed" | "rejected" | "unreviewed";
  label: string;
}> = [
  { value: "under_review", label: "Sedang direview" },
  { value: "confirmed", label: "Terkonfirmasi (E1/Lapangan)" },
  { value: "rejected", label: "Tolak (False Positive)" },
  { value: "unreviewed", label: "Kembalikan ke Belum Direview" },
];

// Mirrors ALLOWED_REVIEW_TRANSITIONS in services/api/app/modules/hotspots/classifier.py
const ALLOWED_REVIEW_TRANSITIONS: Record<string, ReadonlyArray<string>> = {
  unreviewed: ["under_review", "confirmed", "rejected"],
  under_review: ["confirmed", "rejected", "unreviewed"],
  confirmed: ["under_review", "rejected"],
  rejected: ["under_review", "confirmed"],
};

interface HotspotDetailPanelProps {
  hotspotId: string | null;
}

export function HotspotDetailPanel({ hotspotId }: HotspotDetailPanelProps) {
  const { data: user } = useCurrentUser();
  const { data: detail, isLoading, isError, error, refetch } = useHotspotDetail(hotspotId);
  const reviewMutation = useCreateHotspotReview();

  const [targetStatus, setTargetStatus] = useState<
    "under_review" | "confirmed" | "rejected" | "unreviewed"
  >("confirmed");
  const [reason, setReason] = useState("");
  const [feedback, setFeedback] = useState<{ kind: "ok" | "err"; message: string } | null>(null);

  const canReview = Boolean(user?.permissions.includes("review_detections"));

  if (!hotspotId) {
    return (
      <div className="rounded-lg border border-border bg-background p-6">
        <DataStateBoundary
          state="empty"
          title="Pilih salah satu titik rawan"
          description="Klik salah satu kandidat di daftar sebelah kiri untuk memeriksa bukti Sentinel-1 (E1), indikator fisik (E3), paparan estimasi, dan formulir review."
        />
      </div>
    );
  }

  if (isLoading) {
    return (
      <div className="rounded-lg border border-border bg-background p-6">
        <DataStateBoundary state="loading" title="Memuat detail titik rawan..." />
      </div>
    );
  }

  if (isError || !detail) {
    return (
      <div className="rounded-lg border border-border bg-background p-6">
        <DataStateBoundary
          state="error"
          title="Gagal memuat detail titik rawan"
          description={error instanceof Error ? error.message : "Terjadi kesalahan."}
          onRetry={() => void refetch()}
        />
      </div>
    );
  }

  const phys = detail.physical_indicators;
  const numVal = (k: string): number | null =>
    typeof phys[k] === "number" ? (phys[k] as number) : null;
  const demSourceLabel =
    typeof phys.dem_source === "string" && phys.dem_source.toLowerCase().includes("demnas")
      ? "Elevasi (DEMNAS 8 m)"
      : typeof phys.dem_source === "string" && phys.dem_source.toLowerCase().includes("fabdem")
        ? "Elevasi (FABDEM)"
        : "Elevasi (DEM)";
  const inRiverSempadan =
    typeof phys.in_river_sempadan === "boolean" ? phys.in_river_sempadan : null;
  const sempadanOverlapPct = numVal("river_sempadan_overlap_pct");
  const sempadanOverlapHa = numVal("river_sempadan_overlap_ha");

  const mapHref = `/map?bbox=${detail.bbox.join(",")}&mode=3d&layers=karawang-admin-boundaries,karawang-inundation-hotspots,karawang-buildings-openbuildings&focusLayer=karawang-inundation-hotspots&focusId=${encodeURIComponent(detail.id)}`;

  const allowedTargets = ALLOWED_REVIEW_TRANSITIONS[detail.review_status] ?? [];
  const availableReviewTargets = REVIEW_OPTIONS.filter((opt) => allowedTargets.includes(opt.value));
  const effectiveTarget = availableReviewTargets.some((opt) => opt.value === targetStatus)
    ? targetStatus
    : (availableReviewTargets[0]?.value ?? "under_review");

  const handleReviewSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setFeedback(null);
    if (reason.trim().length < 5) {
      setFeedback({ kind: "err", message: "Alasan review wajib diisi (minimal 5 karakter)." });
      return;
    }
    try {
      await reviewMutation.mutateAsync({
        hotspotId: detail.id,
        to_status: effectiveTarget,
        reason: reason.trim(),
      });
      setReason("");
      setFeedback({
        kind: "ok",
        message: "Review tersimpan dan tercatat permanen di audit log.",
      });
    } catch (err) {
      const msg =
        err instanceof ApiProblemError
          ? err.problem.detail
          : err instanceof Error
            ? err.message
            : "Gagal menyimpan review.";
      setFeedback({ kind: "err", message: msg });
    }
  };

  return (
    <div className="space-y-4 rounded-lg border border-border bg-background p-4">
      {/* Header & Map 3D Action */}
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border pb-3">
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-sm font-semibold text-foreground">
              {detail.hotspot_code}
            </span>
            <StatusBadge status={detail.evidence_class} domain="evidence" />
            <StatusBadge status={detail.review_status} domain="review" />
          </div>
          <div className="flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
            <MapPin className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
            <span className="font-medium text-foreground">
              {detail.primary_village ?? "Wilayah buffer"}
            </span>
            {detail.primary_district && <span>· Kec. {detail.primary_district}</span>}
            <span>·</span>
            <span className="tabular-nums">{formatNumberId(detail.area_ha, 2)} ha</span>
          </div>
        </div>

        <Button asChild size="sm" variant="default" className="h-8 text-xs">
          <Link href={mapHref}>
            Lihat di Peta 3D
            <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </Button>
      </div>

      {/* Classification Rationale */}
      <div className="rounded-md border border-border/80 bg-surface/60 p-3 text-xs leading-relaxed text-foreground">
        <div className="mb-1 flex items-center gap-1.5 font-semibold text-foreground">
          <Info className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
          <span>Alasan Klasifikasi (Transparan)</span>
        </div>
        <p>{detail.explanation}</p>
      </div>

      {/* Warning Flags */}
      {detail.flags.length > 0 && (
        <div className="space-y-1.5">
          <div className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
            Catatan Kehati-hatian (Flags)
          </div>
          <div className="flex flex-wrap gap-1.5">
            {detail.flags.map((flag) => (
              <Badge key={flag} variant="warning" className="gap-1 text-[11px] font-normal">
                <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                {FLAG_LABEL[flag] ?? flag}
              </Badge>
            ))}
          </div>
        </div>
      )}

      {/* E1 Satellite Observations */}
      <section className="space-y-2 rounded-md border border-border/70 p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 text-xs font-semibold text-foreground">
            <Satellite className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
            <span>Bukti E1: Arsip Sentinel-1 (2017-2025 · 9 Tahun)</span>
          </div>
          <Badge variant="outline" className="text-[10px]">
            Deskriptif · Bukan probabilitas
          </Badge>
        </div>
        <p className="text-xs font-medium text-foreground tabular-nums">
          {detail.frequency_label ?? "Tidak ada deteksi satelit E1"}
        </p>
        <div className="grid grid-cols-2 gap-2 text-[11px] text-muted-foreground sm:grid-cols-3">
          <div>
            <div className="text-[10px] uppercase">Deteksi Pertama</div>
            <div className="font-medium text-foreground tabular-nums">
              {formatWibDate(detail.first_detected_at)}
            </div>
          </div>
          <div>
            <div className="text-[10px] uppercase">Deteksi Terakhir</div>
            <div className="font-medium text-foreground tabular-nums">
              {formatWibDate(detail.last_detected_at)}
            </div>
          </div>
          <div>
            <div className="text-[10px] uppercase">Konteks Lahan</div>
            <div className="font-medium text-foreground">
              {LAND_CONTEXT_LABEL[detail.land_context] ?? detail.land_context}
            </div>
          </div>
        </div>
      </section>

      {/* E3 Physical Terrain Indicators */}
      <section className="space-y-2 rounded-md border border-border/70 p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div
            className="flex items-center gap-1.5 text-xs font-semibold text-foreground"
            title="Bukti E3 adalah indikator topografi fisik dan zona sempadan sungai untuk membantu menyaring lokasi rawan secara objektif."
          >
            <Compass className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
            <span>Indikator Fisik E3 (Topografi &amp; Sempadan)</span>
          </div>
          <span className="text-[10px] text-muted-foreground">
            E1: Satelit · E2: Laporan BPBD · E3: Topografi
          </span>
        </div>
        <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
          <div
            className="rounded bg-surface/60 p-2"
            title="HAND (Height Above Nearest Drainage): beda tinggi tanah terhadap saluran/sungai terdekat. Makin kecil nilainya, makin mudah tergenang."
          >
            <div className="text-[10px] text-muted-foreground underline decoration-dotted underline-offset-2">
              HAND Rata-rata
            </div>
            <div className="font-semibold text-foreground tabular-nums">
              {numVal("hand_mean_m") !== null
                ? `${formatNumberId(numVal("hand_mean_m"), 2)} m`
                : "—"}
            </div>
            <div className="text-[10px] text-muted-foreground">Tinggi dari saluran</div>
          </div>
          <div
            className="rounded bg-surface/60 p-2"
            title="Tinggi permukaan tanah rata-rata terhadap datum vertikal EGM2008 dari DEMNAS Resmi BIG 8 m."
          >
            <div className="text-[10px] text-muted-foreground">{demSourceLabel}</div>
            <div className="font-semibold text-foreground tabular-nums">
              {numVal("dem_mean_m") !== null
                ? `${formatNumberId(numVal("dem_mean_m"), 1)} mdpl`
                : "—"}
            </div>
            <div className="text-[10px] text-muted-foreground">Datum EGM2008</div>
          </div>
          <div
            className="rounded bg-surface/60 p-2"
            title="Kemiringan lereng permukaan tanah (derajat) setelah penapisan bare-earth untuk meredam tepi atap bangunan."
          >
            <div className="text-[10px] text-muted-foreground underline decoration-dotted underline-offset-2">
              Lereng
            </div>
            <div className="font-semibold text-foreground tabular-nums">
              {numVal("slope_mean_deg") !== null
                ? `${formatNumberId(numVal("slope_mean_deg"), 1)}°`
                : "—"}
            </div>
            <div className="text-[10px] text-muted-foreground">Kemiringan tanah</div>
          </div>
          <div className="rounded bg-surface/60 p-2">
            <div className="text-[10px] text-muted-foreground">Sempadan Sungai (RTRW)</div>
            {inRiverSempadan === true ? (
              <>
                <div className="font-semibold text-teal-700 dark:text-teal-400">
                  Dalam Sempadan
                </div>
                <div className="text-[10px] text-muted-foreground tabular-nums">
                  {sempadanOverlapPct !== null ? `${formatNumberId(sempadanOverlapPct, 1)}%` : "Ya"}
                  {sempadanOverlapHa !== null
                    ? ` (${formatNumberId(sempadanOverlapHa, 2)} ha · K09B)`
                    : " · K09B"}
                </div>
              </>
            ) : inRiverSempadan === false ? (
              <>
                <div className="font-semibold text-foreground">Di luar sempadan</div>
                <div className="text-[10px] text-muted-foreground">RTRW 2025 · K09B</div>
              </>
            ) : (
              <div className="font-semibold text-foreground">—</div>
            )}
          </div>
        </div>
      </section>

      {/* Exposure Estimates */}
      <section className="space-y-2 rounded-md border border-border/70 p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 text-xs font-semibold text-foreground">
            <Building2 className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
            <span>Estimasi Paparan di Poligon Ini</span>
          </div>
          <DataOriginBadge origin="modeled" prototypeSource />
        </div>

        <div className="grid grid-cols-3 gap-2 text-xs">
          <div className="rounded bg-surface/60 p-2">
            <div className="text-[10px] text-muted-foreground">Bangunan (Open Buildings)</div>
            <div className="text-sm font-semibold text-foreground tabular-nums">
              {detail.exposure_summary.buildings_count !== null
                ? formatNumberId(detail.exposure_summary.buildings_count, 0)
                : "—"}
            </div>
            {detail.exposure_summary.building_area_m2 !== null &&
              detail.exposure_summary.building_area_m2 > 0 && (
                <div className="text-[10px] text-muted-foreground tabular-nums">
                  {formatNumberId(detail.exposure_summary.building_area_m2, 0)} m² atap
                </div>
              )}
          </div>
          <div className="rounded bg-surface/60 p-2">
            <div className="flex items-center gap-1 text-[10px] text-muted-foreground">
              <Users className="h-3 w-3" aria-hidden="true" />
              Penduduk (WorldPop)
            </div>
            <div className="text-sm font-semibold text-foreground tabular-nums">
              {detail.exposure_summary.population_estimated !== null
                ? `${formatNumberId(detail.exposure_summary.population_estimated, 0)} jiwa`
                : "—"}
            </div>
            <div className="text-[10px] text-muted-foreground">Proporsi luas sel 100 m</div>
          </div>
          <div className="rounded bg-surface/60 p-2">
            <div className="text-[10px] text-muted-foreground">Fasilitas Kritis (OSM)</div>
            <div className="text-sm font-semibold text-foreground tabular-nums">
              {detail.exposure_summary.facilities_count !== null
                ? formatNumberId(detail.exposure_summary.facilities_count, 0)
                : "—"}
            </div>
            <div className="text-[10px] text-muted-foreground">Titik fasilitas di poligon</div>
          </div>
        </div>

        {detail.exposed_facilities.length > 0 && (
          <div className="pt-1">
            <div className="mb-1 text-[11px] font-medium text-muted-foreground">
              Daftar Fasilitas Terpapar:
            </div>
            <ul className="max-h-28 space-y-1 overflow-y-auto text-[11px]">
              {detail.exposed_facilities.map((fac) => (
                <li
                  key={fac.id}
                  className="flex items-center justify-between rounded bg-surface/40 px-2 py-1"
                >
                  <span className="truncate font-medium text-foreground">
                    {fac.name || "(Tanpa nama OSM)"}
                  </span>
                  <Badge variant="outline" className="ml-2 shrink-0 text-[10px]">
                    {FACILITY_TYPE_LABEL[fac.facility_type] ?? fac.facility_type}
                  </Badge>
                </li>
              ))}
            </ul>
          </div>
        )}
        <p className="text-[10px] text-muted-foreground">
          {detail.exposure_summary.source_note} Bukan data korban terdampak aktual atau sensus BPS.
        </p>
      </section>

      {/* Linked E2 Events */}
      <section className="space-y-2 rounded-md border border-border/70 p-3">
        <div className="flex items-center justify-between text-xs font-semibold text-foreground tabular-nums">
          <span>Bukti E2 — Kejadian Banjir Tertaut ({detail.evidence.length})</span>
        </div>
        {detail.evidence.length === 0 ? (
          <p className="text-xs text-muted-foreground">
            Belum ada catatan kejadian banjir presisi yang tertaut ke poligon ini.
          </p>
        ) : (
          <ul className="space-y-1.5 text-xs">
            {detail.evidence.map((ev) => (
              <li key={ev.id} className="rounded border border-border/60 bg-surface/40 p-2">
                <div className="flex flex-wrap items-center justify-between gap-1">
                  <span className="font-medium text-foreground">
                    {ev.event_title ?? ev.evidence_type}
                  </span>
                  {ev.location_precision && (
                    <Badge variant="secondary" className="text-[10px]">
                      Presisi: {ev.location_precision}
                    </Badge>
                  )}
                </div>
                <div className="mt-0.5 text-[11px] text-muted-foreground">
                  {ev.event_start || ev.time_precision === "unknown"
                    ? formatEventDateByPrecision(ev.event_start, ev.time_precision)
                    : ""}
                  {ev.source_reference ? ` · Sumber: ${ev.source_reference}` : ""}
                </div>
                {ev.note && <p className="mt-1 text-[11px] text-muted-foreground">{ev.note}</p>}
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Human-in-the-Loop Audited Review Form */}
      <section className="space-y-2.5 rounded-md border border-primary/25 bg-primary/[0.02] p-3">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-foreground">
          <ShieldCheck className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
          <span>Tinjauan Analis / Operator (Ber-Audit)</span>
        </div>

        {canReview ? (
          <form onSubmit={handleReviewSubmit} className="space-y-2.5">
            <div>
              <label
                htmlFor="review-status-select"
                className="mb-1 block text-[11px] font-medium text-muted-foreground"
              >
                Ubah Status Review
              </label>
              <select
                id="review-status-select"
                value={effectiveTarget}
                onChange={(e) =>
                  setTargetStatus(
                    e.target.value as "under_review" | "confirmed" | "rejected" | "unreviewed",
                  )
                }
                className="h-8 w-full rounded-md border border-border bg-background px-2.5 text-xs text-foreground focus:outline-none focus:ring-2 focus:ring-primary/30"
              >
                {availableReviewTargets.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="review-reason-input"
                className="mb-1 block text-[11px] font-medium text-muted-foreground"
              >
                Alasan &amp; Rujukan Verifikasi (Wajib)
              </label>
              <textarea
                id="review-reason-input"
                rows={2}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="Contoh: Dikonfirmasi sesuai laporan genangan warga & foto lapangan, atau ditolak karena pantulan atap pabrik..."
                className="w-full rounded-md border border-border bg-background p-2 text-xs text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary/30"
                required
              />
            </div>

            {feedback && (
              <div
                role={feedback.kind === "err" ? "alert" : "status"}
                aria-live="polite"
                className={`flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs ${
                  feedback.kind === "ok" ? "bg-success/10 text-success" : "bg-danger/10 text-danger"
                }`}
              >
                {feedback.kind === "ok" ? (
                  <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                ) : (
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                )}
                <span>{feedback.message}</span>
              </div>
            )}

            <Button
              type="submit"
              size="sm"
              className="h-8 text-xs"
              disabled={reviewMutation.isPending}
            >
              {reviewMutation.isPending ? "Menyimpan..." : "Simpan Keputusan Review"}
            </Button>
          </form>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
            <span>
              Masuk sebagai <strong className="text-foreground">analyst</strong> atau{" "}
              <strong className="text-foreground">operator</strong> untuk melakukan review titik
              rawan.
            </span>
            <Button asChild variant="outline" size="sm" className="h-7 text-xs">
              <Link href="/login">Masuk Akun</Link>
            </Button>
          </div>
        )}

        {/* Append-only review history */}
        <div className="border-t border-border/70 pt-2.5">
          <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-semibold text-muted-foreground tabular-nums">
            <History className="h-3 w-3" aria-hidden="true" />
            <span>Riwayat Review ({detail.reviews.length})</span>
          </div>
          {detail.reviews.length === 0 ? (
            <p className="text-[11px] text-muted-foreground">Belum ada catatan review.</p>
          ) : (
            <ul className="space-y-1.5 text-[11px]">
              {detail.reviews.map((rv) => (
                <li key={rv.id} className="rounded bg-background p-2 border border-border/60">
                  <div className="flex flex-wrap items-center justify-between gap-1">
                    <span className="font-medium text-foreground">{rv.reviewer_name}</span>
                    <span className="inline-flex items-center gap-1 text-[10px] text-muted-foreground tabular-nums">
                      <Clock className="h-3 w-3" aria-hidden="true" />
                      {formatWibDateTime(rv.reviewed_at)}
                    </span>
                  </div>
                  <div className="mt-0.5 text-[10px] text-muted-foreground">
                    {rv.from_status} → <strong className="text-foreground">{rv.to_status}</strong>
                  </div>
                  <p className="mt-1 text-foreground">{rv.reason}</p>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

      {/* Lineage footer */}
      <div className="border-t border-border/60 pt-2 text-[10px] text-muted-foreground">
        Metodologi: <span className="font-mono">{detail.methodology_code}</span> (
        {detail.methodology_version}, {detail.validation_status}) · Run{" "}
        <span className="font-mono">{detail.analysis_run_id.slice(0, 8)}</span>
      </div>
    </div>
  );
}
