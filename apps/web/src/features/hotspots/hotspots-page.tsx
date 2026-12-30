"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  Download,
  ExternalLink,
  Flame,
  History,
  ListOrdered,
  Plus,
  Search,
} from "lucide-react";

import { SourceFootnote } from "@/components/data-display/source-footnote";
import { DataOriginBadge } from "@/components/feedback/data-origin-badge";
import { DataStateBoundary } from "@/components/feedback/data-state-boundary";
import { StatusBadge } from "@/components/feedback/status-badge";
import { PageHeader } from "@/components/layout/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { HotspotDetailPanel } from "@/features/hotspots/hotspot-detail-panel";
import { ApiProblemError } from "@/lib/api/client";
import {
  useAreasList,
  useCreateFloodEvent,
  useCurrentUser,
  useFloodEvents,
  useHotspotSummary,
  useHotspots,
  useVillageRanking,
} from "@/lib/api/queries";
import { formatEventDateByPrecision, formatNumberId } from "@/lib/format";

const LAND_LABEL_SHORT: Record<string, string> = {
  settlement: "Permukiman",
  cropland: "Sawah",
  aquaculture: "Tambak",
  mixed: "Campuran",
  other: "Lainnya",
};

const EVIDENCE_PROFILE_META: Record<
  "e1_and_e2" | "e1_only" | "e2_reported_only",
  { label: string; title: string; variant: "default" | "secondary" | "outline" }
> = {
  e1_and_e2: {
    label: "E1 + E2",
    title: "Didukung indikasi satelit Sentinel-1 (E1) dan kejadian banjir terverifikasi BPBD (E2).",
    variant: "default",
  },
  e2_reported_only: {
    label: "E2 Saja (BPBD)",
    title:
      "Dilaporkan terverifikasi oleh BPBD tanpa poligon E1 permukiman (blind spot radar perkotaan padat atau genangan cepat surut).",
    variant: "secondary",
  },
  e1_only: {
    label: "E1 Saja",
    title: "Baru terindikasi satelit Sentinel-1 (E1), belum ada catatan kejadian BPBD tertaut.",
    variant: "outline",
  },
};

type ActiveTab = "hotspots" | "ranking" | "events";

export function HotspotsPageClient() {
  const searchParams = useSearchParams();
  const urlTabParam = searchParams.get("tab");
  const urlSelectedParam = searchParams.get("selected");

  const [tabOverride, setTabOverride] = useState<{
    baseUrlTab: string | null;
    value: ActiveTab;
  } | null>(null);
  const [selectedOverride, setSelectedOverride] = useState<{
    baseUrlSelected: string | null;
    value: string | null;
  } | null>(null);

  const activeTab: ActiveTab =
    tabOverride && tabOverride.baseUrlTab === urlTabParam
      ? tabOverride.value
      : urlTabParam === "ranking" || urlTabParam === "events"
        ? urlTabParam
        : "hotspots";

  const selectedHotspotId =
    selectedOverride && selectedOverride.baseUrlSelected === urlSelectedParam
      ? selectedOverride.value
      : urlSelectedParam;

  const setActiveTab = (next: ActiveTab) =>
    setTabOverride({ baseUrlTab: urlTabParam, value: next });
  const setSelectedHotspotId = (next: string | null) =>
    setSelectedOverride({ baseUrlSelected: urlSelectedParam, value: next });

  // Hotspot filters (default: settlement & mixed to separate cropland cleanly)
  const [landContext, setLandContext] = useState<string>("settlement_and_mixed");
  const [evidenceClass, setEvidenceClass] = useState<string>("");
  const [reviewStatus, setReviewStatus] = useState<string>("active");
  const [districtId, setDistrictId] = useState<string>("");
  const [sortBy, setSortBy] = useState<string>("priority");
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [pageOffset, setPageOffset] = useState<number>(0);

  // Village ranking controls (FR-10: balanced E1 satellite + verified E2 BPBD)
  const [rankingScope, setRankingScope] = useState<"settlement_and_mixed" | "all_active">(
    "settlement_and_mixed",
  );
  const [rankingEvidenceFilter, setRankingEvidenceFilter] = useState<
    "all" | "e1_and_e2" | "e1_only" | "e2_reported_only"
  >("all");
  const [rankingSort, setRankingSort] = useState<
    "buildings" | "population" | "facilities" | "hotspot_area" | "hotspot_count" | "events"
  >("buildings");
  const [rankingDistrictId, setRankingDistrictId] = useState<string>("");

  // Manual flood event form state
  const [showEventForm, setShowEventForm] = useState(false);
  const [evTitle, setEvTitle] = useState("");
  const [evDate, setEvDate] = useState("2025-02-20");
  const [evPrecision, setEvPrecision] = useState<
    "exact" | "approximate" | "street" | "village" | "district" | "regency"
  >("exact");
  const [evLon, setEvLon] = useState("");
  const [evLat, setEvLat] = useState("");
  const [evAreaId, setEvAreaId] = useState("");
  const [evSourceType, setEvSourceType] = useState<
    "bpbd" | "bnpb" | "pemda" | "field_survey" | "news_media" | "community" | "other"
  >("bpbd");
  const [evSourceRef, setEvSourceRef] = useState("");
  const [evDepthCm, setEvDepthCm] = useState("");
  const [evVerification, setEvVerification] = useState<"unverified" | "verified">("verified");
  const [evFeedback, setEvFeedback] = useState<{ kind: "ok" | "err"; message: string } | null>(
    null,
  );

  const { data: user } = useCurrentUser();
  const { data: summary } = useHotspotSummary(true);
  const { data: districtsRes } = useAreasList("district");
  const { data: villagesRes } = useAreasList("village");

  const {
    data: hotspotsRes,
    isLoading: hotspotsLoading,
    isError: hotspotsError,
    error: hotspotsErrObj,
    refetch: refetchHotspots,
  } = useHotspots({
    land_context: landContext,
    evidence_class: evidenceClass || undefined,
    review_status: reviewStatus,
    admin_area_id: districtId || undefined,
    q: searchQuery || undefined,
    sort_by: sortBy,
    limit: 30,
    offset: pageOffset,
  });

  const {
    data: rankingRes,
    isLoading: rankingLoading,
    isError: rankingError,
    refetch: refetchRanking,
  } = useVillageRanking({
    land_scope: rankingScope,
    evidence_filter: rankingEvidenceFilter,
    district_id: rankingDistrictId || undefined,
    sort_by: rankingSort,
    limit: 200,
  });

  const {
    data: eventsRes,
    isLoading: eventsLoading,
    isError: eventsError,
    refetch: refetchEvents,
  } = useFloodEvents();
  const createEventMutation = useCreateFloodEvent();

  const canManageEvents = Boolean(user?.permissions.includes("manage_events"));

  const effectiveSelectedHotspotId = selectedHotspotId ?? hotspotsRes?.data?.[0]?.id ?? null;

  const handleEventSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setEvFeedback(null);
    const parsedLon = evLon.trim() ? Number(evLon.trim()) : null;
    const parsedLat = evLat.trim() ? Number(evLat.trim()) : null;
    const parsedDepth = evDepthCm.trim() ? Number(evDepthCm.trim()) : null;

    if (
      (evPrecision === "exact" || evPrecision === "street" || evPrecision === "approximate") &&
      (parsedLon === null ||
        parsedLat === null ||
        !Number.isFinite(parsedLon) ||
        !Number.isFinite(parsedLat))
    ) {
      setEvFeedback({
        kind: "err",
        message:
          "Untuk presisi exact/street/approximate, wajib mengisi koordinat bujur (lon) & lintang (lat).",
      });
      return;
    }

    try {
      const res = await createEventMutation.mutateAsync({
        title: evTitle.trim(),
        event_start: `${evDate}T00:00:00+07:00`,
        time_precision: "date",
        location_precision: evPrecision,
        lon: parsedLon,
        lat: parsedLat,
        admin_area_id: evAreaId || null,
        source_type: evSourceType,
        source_reference: evSourceRef.trim(),
        reported_depth_cm: parsedDepth,
        verification_status: evVerification,
      });
      setEvFeedback({
        kind: "ok",
        message: `Kejadian tersimpan (${res.linked_area_count} wilayah, ${res.linked_hotspot_ids.length} titik rawan tertaut, ${res.promoted_hotspot_ids.length} naik ke Terkonfirmasi). ${res.link_policy_note}`,
      });
      setEvTitle("");
      setEvSourceRef("");
      setEvDepthCm("");
      void refetchEvents();
    } catch (err) {
      const msg =
        err instanceof ApiProblemError
          ? err.problem.detail
          : err instanceof Error
            ? err.message
            : "Gagal menyimpan kejadian banjir.";
      setEvFeedback({ kind: "err", message: msg });
    }
  };

  return (
    <div className="mx-auto max-w-7xl space-y-4 p-4 md:p-6">
      <PageHeader
        title="Titik Rawan Genangan"
        description="Analisis bukti E1 (Sentinel-1 Dual-Pol 10 m, 2017-2025), E2 (kejadian banjir terverifikasi BPBD), E3 (FABDEM/lereng/sungai resmi), review analis ber-audit, dan peringkat desa transparan."
        badges={
          <>
            <DataOriginBadge origin="processed" prototypeSource />
            <Badge variant="outline">v1-candidate · unvalidated</Badge>
          </>
        }
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button asChild size="sm" variant="outline" className="gap-1.5">
              <a
                href={`/api/v1/exports/hotspots?format=csv&land_context=${encodeURIComponent(landContext)}${evidenceClass ? `&evidence_class=${encodeURIComponent(evidenceClass)}` : ""}`}
                download
              >
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                <span>CSV</span>
              </a>
            </Button>
            <Button asChild size="sm" variant="outline" className="gap-1.5">
              <a
                href={`/api/v1/exports/hotspots?format=geojson&land_context=${encodeURIComponent(landContext)}${evidenceClass ? `&evidence_class=${encodeURIComponent(evidenceClass)}` : ""}`}
                download
              >
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                <span>GeoJSON</span>
              </a>
            </Button>
            <Button asChild size="sm" variant="outline">
              <Link href="/map?layers=karawang-admin-boundaries,karawang-inundation-hotspots">
                Lihat di Map Explorer
                <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </Button>
          </div>
        }
      />

      {/* Compact Summary Strip */}
      {summary && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Card>
            <CardContent className="p-3.5">
              <div className="text-[11px] text-muted-foreground">
                Permukiman &amp; Campuran (Aktif)
              </div>
              <div className="mt-1 text-xl font-semibold text-foreground tabular-nums">
                {formatNumberId(summary.settlement_and_mixed_active, 0)}
              </div>
              <div className="mt-0.5 text-[11px] text-muted-foreground tabular-nums">
                Permukiman: {formatNumberId(summary.by_land_context.settlement ?? 0, 0)} · Campuran:{" "}
                {formatNumberId(summary.by_land_context.mixed ?? 0, 0)} · Tambak:{" "}
                {formatNumberId(summary.by_land_context.aquaculture ?? 0, 0)}
              </div>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-3.5">
              <div className="text-[11px] text-muted-foreground">
                Terkonfirmasi (E1+E2 / Analis)
              </div>
              <div className="mt-1 text-xl font-semibold text-foreground tabular-nums">
                {formatNumberId(summary.by_evidence_class.confirmed ?? 0, 0)}
              </div>
              <div className="mt-0.5 text-[11px] text-muted-foreground tabular-nums">
                Terindikasi satelit:{" "}
                {formatNumberId(summary.by_evidence_class.satellite_indicated ?? 0, 0)}
              </div>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-3.5">
              <div className="text-[11px] text-muted-foreground">Status Review</div>
              <div className="mt-1 text-xl font-semibold text-foreground tabular-nums">
                {formatNumberId(summary.by_review_status.unreviewed ?? 0, 0)}{" "}
                <span className="text-xs font-normal text-muted-foreground">belum direview</span>
              </div>
              <div className="mt-0.5 text-[11px] text-muted-foreground tabular-nums">
                Ditolak: {formatNumberId(summary.by_review_status.rejected ?? 0, 0)} · Sedang:{" "}
                {formatNumberId(summary.by_review_status.under_review ?? 0, 0)}
              </div>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-3.5">
              <div className="text-[11px] text-muted-foreground">Poligon Sawah (Terpisah)</div>
              <div className="mt-1 text-xl font-semibold text-foreground tabular-nums">
                {formatNumberId(summary.cropland_active, 0)}
              </div>
              <div className="mt-0.5 text-[11px] text-muted-foreground">
                Dipisahkan default dari permukiman
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Navigation Tabs */}
      <div className="flex flex-wrap items-center gap-1 border-b border-border pb-2" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "hotspots"}
          onClick={() => setActiveTab("hotspots")}
          className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
            activeTab === "hotspots"
              ? "bg-primary text-primary-foreground"
              : "text-muted-foreground hover:bg-accent hover:text-foreground"
          }`}
        >
          <Flame className="h-3.5 w-3.5" aria-hidden="true" />
          Daftar &amp; Review Titik Rawan
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "ranking"}
          onClick={() => setActiveTab("ranking")}
          className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
            activeTab === "ranking"
              ? "bg-primary text-primary-foreground"
              : "text-muted-foreground hover:bg-accent hover:text-foreground"
          }`}
        >
          <ListOrdered className="h-3.5 w-3.5" aria-hidden="true" />
          Peringkat Desa (Transparan)
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "events"}
          onClick={() => setActiveTab("events")}
          className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
            activeTab === "events"
              ? "bg-primary text-primary-foreground"
              : "text-muted-foreground hover:bg-accent hover:text-foreground"
          }`}
        >
          <History className="h-3.5 w-3.5" aria-hidden="true" />
          Kejadian Banjir (E2 &amp; Input Manual)
          {eventsRes && eventsRes.meta.total > 0 && (
            <Badge variant="secondary" className="ml-1 text-[10px] tabular-nums">
              {eventsRes.meta.total}
            </Badge>
          )}
        </button>
      </div>

      {/* TAB 1: HOTSPOT LIST + DETAIL & REVIEW */}
      {activeTab === "hotspots" && (
        <div className="space-y-4">
          {/* Filter Bar */}
          <div className="grid gap-2 rounded-lg border border-border bg-background p-3 sm:grid-cols-2 lg:grid-cols-12">
            <div className="relative min-w-0 lg:col-span-3">
              <Search
                className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-foreground"
                aria-hidden="true"
              />
              <input
                type="text"
                aria-label="Cari kode titik rawan, desa, atau kecamatan"
                value={searchQuery}
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                  setPageOffset(0);
                }}
                placeholder="Cari kode (KRW-HS-...) atau desa/kecamatan..."
                className="h-8 w-full rounded-md border border-border bg-background pl-8 pr-2.5 text-xs text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary/30"
              />
            </div>

            <select
              aria-label="Filter konteks lahan"
              value={landContext}
              onChange={(e) => {
                setLandContext(e.target.value);
                setPageOffset(0);
              }}
              className="h-8 min-w-0 rounded-md border border-border bg-background px-2 text-xs text-foreground lg:col-span-2"
            >
              <option value="settlement_and_mixed">Permukiman &amp; Campuran</option>
              <option value="settlement">Permukiman saja (&gt;=25%)</option>
              <option value="mixed">Campuran saja</option>
              <option value="aquaculture">Tambak / Pesisir</option>
              <option value="cropland">Sawah / Pertanian</option>
              <option value="all">Semua (termasuk Sawah)</option>
            </select>

            <select
              aria-label="Filter kelas bukti"
              value={evidenceClass}
              onChange={(e) => {
                setEvidenceClass(e.target.value);
                setPageOffset(0);
              }}
              className="h-8 min-w-0 rounded-md border border-border bg-background px-2 text-xs text-foreground lg:col-span-2"
            >
              <option value="">Semua Kelas Bukti</option>
              <option value="at_least_satellite">≥ Terindikasi Satelit (E1/E2)</option>
              <option value="confirmed">Terkonfirmasi (E1+E2)</option>
              <option value="satellite_indicated">Terindikasi Satelit (E1)</option>
              <option value="reported">Dilaporkan (E2)</option>
              <option value="topographic_potential">Potensi Topografis (E3)</option>
            </select>

            <select
              aria-label="Filter kecamatan"
              value={districtId}
              onChange={(e) => {
                setDistrictId(e.target.value);
                setPageOffset(0);
              }}
              className="h-8 min-w-0 rounded-md border border-border bg-background px-2 text-xs text-foreground lg:col-span-2"
            >
              <option value="">Semua Kecamatan (30)</option>
              {(districtsRes?.data ?? []).map((d) => (
                <option key={d.id} value={d.id}>
                  Kec. {d.name}
                </option>
              ))}
            </select>

            <div className="flex min-w-0 gap-1.5 sm:col-span-2 lg:col-span-3">
              <select
                aria-label="Filter status review"
                value={reviewStatus}
                onChange={(e) => {
                  setReviewStatus(e.target.value);
                  setPageOffset(0);
                }}
                className="h-8 min-w-0 flex-1 rounded-md border border-border bg-background px-2 text-xs text-foreground"
              >
                <option value="active">Aktif (non-ditolak)</option>
                <option value="unreviewed">Belum direview</option>
                <option value="under_review">Sedang direview</option>
                <option value="confirmed">Terkonfirmasi</option>
                <option value="rejected">Ditolak</option>
                <option value="all">Semua Status</option>
              </select>
              <select
                aria-label="Urutkan"
                value={sortBy}
                onChange={(e) => {
                  setSortBy(e.target.value);
                  setPageOffset(0);
                }}
                className="h-8 min-w-0 flex-1 rounded-md border border-border bg-background px-2 text-xs text-foreground"
              >
                <option value="priority">Urut: Prioritas</option>
                <option value="buildings">Urut: Bangunan</option>
                <option value="population">Urut: Penduduk</option>
                <option value="frequency">Urut: Frekuensi S1</option>
                <option value="area">Urut: Luas (ha)</option>
              </select>
            </div>
          </div>

          {/* Master-Detail Grid */}
          <div className="grid gap-4 lg:grid-cols-12">
            <div className="space-y-2 lg:col-span-5">
              {hotspotsLoading ? (
                <DataStateBoundary state="loading" title="Memuat daftar titik rawan..." />
              ) : hotspotsError ? (
                <DataStateBoundary
                  state="error"
                  title="Gagal memuat titik rawan"
                  description={hotspotsErrObj instanceof Error ? hotspotsErrObj.message : undefined}
                  onRetry={() => void refetchHotspots()}
                />
              ) : !hotspotsRes || hotspotsRes.data.length === 0 ? (
                <DataStateBoundary
                  state="empty"
                  title="Tidak ada titik rawan sesuai filter"
                  description="Ubah filter konteks lahan, kelas bukti, atau kecamatan untuk melihat kandidat lainnya."
                />
              ) : (
                <>
                  <div className="flex items-center justify-between text-xs text-muted-foreground">
                    <span className="tabular-nums">
                      Menampilkan {pageOffset + 1}–
                      {Math.min(pageOffset + hotspotsRes.data.length, hotspotsRes.meta.total)} dari{" "}
                      <strong className="text-foreground">
                        {formatNumberId(hotspotsRes.meta.total, 0)}
                      </strong>{" "}
                      titik rawan
                    </span>
                    <div className="flex gap-1">
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        className="h-7 px-2 text-[11px]"
                        disabled={pageOffset === 0}
                        onClick={() => setPageOffset((p) => Math.max(0, p - 30))}
                      >
                        Sebelumnya
                      </Button>
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        className="h-7 px-2 text-[11px]"
                        disabled={pageOffset + 30 >= hotspotsRes.meta.total}
                        onClick={() => setPageOffset((p) => p + 30)}
                      >
                        Berikutnya
                      </Button>
                    </div>
                  </div>

                  <div className="space-y-2">
                    {hotspotsRes.data.map((hs) => {
                      const isSelected = hs.id === effectiveSelectedHotspotId;
                      return (
                        <button
                          key={hs.id}
                          type="button"
                          aria-pressed={isSelected}
                          onClick={() => setSelectedHotspotId(hs.id)}
                          className={`w-full rounded-lg border p-3 text-left transition-colors ${
                            isSelected
                              ? "border-primary bg-primary/[0.04] ring-1 ring-primary/30"
                              : "border-border bg-background hover:bg-surface/60"
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-mono text-xs font-semibold text-foreground">
                              {hs.hotspot_code}
                            </span>
                            <div className="flex items-center gap-1">
                              <Badge variant="outline" className="text-[10px]">
                                {LAND_LABEL_SHORT[hs.land_context] ?? hs.land_context}
                              </Badge>
                              <StatusBadge status={hs.evidence_class} domain="evidence" />
                            </div>
                          </div>
                          <div className="mt-1 text-xs font-medium text-foreground">
                            {hs.primary_village ?? "Buffer Karawang"}
                            {hs.primary_district ? ` · Kec. ${hs.primary_district}` : ""}
                          </div>
                          <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[11px] text-muted-foreground tabular-nums">
                            <span>{formatNumberId(hs.area_ha, 2)} ha</span>
                            {hs.detection_count !== null && hs.observation_count !== null && (
                              <span>
                                S1: {hs.detection_count}/{hs.observation_count} (
                                {((hs.frequency_ratio ?? 0) * 100).toFixed(1)}%)
                              </span>
                            )}
                            <span className="inline-flex items-center gap-1 text-foreground">
                              <Building2
                                className="h-3 w-3 text-muted-foreground"
                                aria-hidden="true"
                              />
                              {hs.exposure_summary.buildings_count !== null
                                ? formatNumberId(hs.exposure_summary.buildings_count, 0)
                                : "—"}
                            </span>
                          </div>
                        </button>
                      );
                    })}
                  </div>
                </>
              )}
            </div>

            <div className="lg:col-span-7">
              <div className="sticky top-4">
                <HotspotDetailPanel
                  key={effectiveSelectedHotspotId ?? "empty"}
                  hotspotId={effectiveSelectedHotspotId}
                />
              </div>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: TRANSPARENT VILLAGE RANKING */}
      {activeTab === "ranking" && (
        <Card>
          <CardHeader className="pb-3">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <CardTitle>Peringkat Desa / Kelurahan Transparan (E1 + E2)</CardTitle>
                <CardDescription>
                  Diurutkan berdasarkan indikator mentah tanpa skor risiko komposit. Mencakup desa
                  dengan titik rawan satelit (E1) sekaligus desa bersejarah banjir terverifikasi
                  BPBD (E2) agar kawasan permukiman padat yang tertutup blind spot radar C-band
                  tetap terlihat.
                </CardDescription>
              </div>
              <DataOriginBadge origin="modeled" prototypeSource />
            </div>

            <div className="mt-3 flex flex-wrap items-center gap-2">
              <select
                aria-label="Cakupan konteks lahan peringkat desa"
                value={rankingScope}
                onChange={(e) =>
                  setRankingScope(e.target.value as "settlement_and_mixed" | "all_active")
                }
                className="h-8 cursor-pointer rounded-md border border-border bg-background px-2.5 text-xs text-foreground"
              >
                <option value="settlement_and_mixed">
                  Permukiman &amp; Campuran (tanpa sawah murni)
                </option>
                <option value="all_active">Semua Hotspot Aktif (termasuk sawah)</option>
              </select>

              <select
                aria-label="Filter profil bukti peringkat desa"
                value={rankingEvidenceFilter}
                onChange={(e) =>
                  setRankingEvidenceFilter(
                    e.target.value as "all" | "e1_and_e2" | "e1_only" | "e2_reported_only",
                  )
                }
                className="h-8 cursor-pointer rounded-md border border-border bg-background px-2.5 text-xs text-foreground"
              >
                <option value="all">Semua Profil Bukti (E1 + E2)</option>
                <option value="e1_and_e2">Gabungan Satelit &amp; BPBD (E1 + E2)</option>
                <option value="e2_reported_only">
                  Laporan BPBD Saja (E2 / Blind Spot SAR)
                </option>
                <option value="e1_only">Indikasi Satelit Saja (E1)</option>
              </select>

              <select
                aria-label="Filter kecamatan peringkat desa"
                value={rankingDistrictId}
                onChange={(e) => setRankingDistrictId(e.target.value)}
                className="h-8 cursor-pointer rounded-md border border-border bg-background px-2.5 text-xs text-foreground"
              >
                <option value="">Semua Kecamatan (30)</option>
                {(districtsRes?.data ?? []).map((d) => (
                  <option key={d.id} value={d.id}>
                    Kec. {d.name}
                  </option>
                ))}
              </select>

              <select
                aria-label="Urutkan peringkat desa"
                value={rankingSort}
                onChange={(e) =>
                  setRankingSort(
                    e.target.value as
                      | "buildings"
                      | "population"
                      | "facilities"
                      | "hotspot_area"
                      | "hotspot_count"
                      | "events",
                  )
                }
                className="h-8 cursor-pointer rounded-md border border-border bg-background px-2.5 text-xs text-foreground"
              >
                <option value="buildings">Urut: Estimasi Bangunan Terpapar</option>
                <option value="events">Urut: Kejadian Banjir BPBD (E2)</option>
                <option value="population">Urut: Estimasi Penduduk Terpapar</option>
                <option value="facilities">Urut: Fasilitas Kritis Terpapar</option>
                <option value="hotspot_area">Urut: Luas Titik Rawan (ha)</option>
                <option value="hotspot_count">Urut: Jumlah Titik Rawan (E1)</option>
              </select>

              {rankingRes && (
                <span className="ml-auto text-xs text-muted-foreground tabular-nums">
                  {formatNumberId(rankingRes.meta.total, 0)} desa tercakup
                </span>
              )}
            </div>
          </CardHeader>

          <CardContent>
            {rankingLoading ? (
              <DataStateBoundary state="loading" title="Memuat peringkat desa..." />
            ) : rankingError ? (
              <DataStateBoundary
                state="error"
                title="Gagal memuat peringkat desa"
                onRetry={() => void refetchRanking()}
              />
            ) : !rankingRes || rankingRes.data.length === 0 ? (
              <DataStateBoundary
                state="empty"
                title="Belum ada desa pada filter ini"
                description="Ubah filter kecamatan, profil bukti, atau cakupan konteks lahan."
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-border bg-surface/60 text-[11px] text-muted-foreground">
                    <tr>
                      <th className="px-2.5 py-2 font-medium">#</th>
                      <th className="px-2.5 py-2 font-medium">Desa / Kelurahan</th>
                      <th className="px-2.5 py-2 font-medium">Kecamatan</th>
                      <th className="px-2.5 py-2 font-medium">Profil Bukti</th>
                      <th className="px-2.5 py-2 text-right font-medium whitespace-nowrap">
                        Kejadian BPBD (E2)
                      </th>
                      <th className="px-2.5 py-2 text-right font-medium whitespace-nowrap">
                        Titik Rawan (E1)
                      </th>
                      <th className="px-2.5 py-2 text-right font-medium">Luas (ha)</th>
                      <th className="px-2.5 py-2 text-right font-medium whitespace-nowrap">
                        Est. Bangunan
                      </th>
                      <th className="px-2.5 py-2 text-right font-medium whitespace-nowrap">
                        Est. Penduduk
                      </th>
                      <th className="px-2.5 py-2 text-right font-medium">Fasilitas</th>
                      <th className="px-2.5 py-2 text-right font-medium">Peta</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/70">
                    {rankingRes.data.map((v) => {
                      const profMeta =
                        EVIDENCE_PROFILE_META[v.evidence_profile] ?? EVIDENCE_PROFILE_META.e1_only;
                      const mapLayers =
                        v.evidence_profile === "e2_reported_only"
                          ? "karawang-admin-boundaries,karawang-flood-events,karawang-inundation-hotspots"
                          : "karawang-admin-boundaries,karawang-inundation-hotspots,karawang-buildings-openbuildings,karawang-flood-events";
                      return (
                        <tr key={v.admin_area_id} className="hover:bg-surface/40">
                          <td className="px-2.5 py-2 text-muted-foreground tabular-nums">
                            {v.rank}
                          </td>
                          <td className="px-2.5 py-2 font-medium text-foreground">
                            {v.village_name}
                          </td>
                          <td className="px-2.5 py-2 text-muted-foreground">{v.district_name}</td>
                          <td className="px-2.5 py-2">
                            <Badge
                              variant={profMeta.variant}
                              title={profMeta.title}
                              className="whitespace-nowrap text-[10px]"
                            >
                              {profMeta.label}
                            </Badge>
                          </td>
                          <td className="px-2.5 py-2 text-right font-medium tabular-nums">
                            {v.verified_event_count > 0 ? (
                              <span className="text-foreground">
                                {formatNumberId(v.verified_event_count, 0)}
                              </span>
                            ) : (
                              <span className="text-muted-foreground">0</span>
                            )}
                          </td>
                          <td className="px-2.5 py-2 text-right tabular-nums">
                            {formatNumberId(v.hotspot_count, 0)}
                            {v.confirmed_count > 0 && (
                              <span className="ml-1 text-[10px] text-danger">
                                ({v.confirmed_count} konf.)
                              </span>
                            )}
                          </td>
                          <td className="px-2.5 py-2 text-right tabular-nums">
                            {v.hotspot_count > 0 ? formatNumberId(v.hotspot_area_ha, 2) : "-"}
                          </td>
                          <td className="px-2.5 py-2 text-right font-medium text-foreground tabular-nums">
                            {v.exposed_buildings !== null
                              ? formatNumberId(v.exposed_buildings, 0)
                              : "-"}
                          </td>
                          <td className="px-2.5 py-2 text-right tabular-nums">
                            {v.exposed_population !== null
                              ? `${formatNumberId(v.exposed_population, 0)} jiwa`
                              : "-"}
                          </td>
                          <td className="px-2.5 py-2 text-right tabular-nums">
                            {v.exposed_facilities !== null
                              ? formatNumberId(v.exposed_facilities, 0)
                              : "-"}
                          </td>
                          <td className="px-2.5 py-2 text-right">
                            {v.bbox && (
                              <Button asChild size="sm" variant="ghost" className="h-7 px-2 text-xs">
                                <Link
                                  href={`/map?bbox=${v.bbox.join(",")}&mode=3d&layers=${mapLayers}&focusLayer=karawang-admin-boundaries&focusId=${encodeURIComponent(v.admin_area_id)}`}
                                  aria-label={`Lihat Desa ${v.village_name} di Peta 3D`}
                                >
                                  Lihat di Peta
                                  <ExternalLink className="h-3 w-3" aria-hidden="true" />
                                </Link>
                              </Button>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* TAB 3: FLOOD EVENTS E2 & MANUAL ANALYST ENTRY */}
      {activeTab === "events" && (
        <div className="space-y-4">
          <Card>
            <CardHeader className="pb-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle>
                    Kejadian Banjir Historis (Bukti E2 &amp; Input Manual Analis)
                  </CardTitle>
                  <CardDescription>
                    Presisi lokasi dicatat jujur: laporan presisi kabupaten/kecamatan (mis. BNPB
                    DIBI) hanya ditautkan ke wilayah administrasi dan tidak otomatis mengonfirmasi
                    poligon titik rawan individual.
                  </CardDescription>
                </div>
                {canManageEvents ? (
                  <Button
                    type="button"
                    size="sm"
                    className="h-8 text-xs"
                    onClick={() => setShowEventForm((v) => !v)}
                  >
                    <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                    {showEventForm ? "Tutup Formulir" : "Catat Kejadian Baru"}
                  </Button>
                ) : (
                  <Button asChild variant="outline" size="sm" className="h-8 text-xs">
                    <Link href="/login">Masuk sebagai Analyst untuk Input</Link>
                  </Button>
                )}
              </div>
            </CardHeader>

            <CardContent className="space-y-4">
              {showEventForm && canManageEvents && (
                <form
                  onSubmit={handleEventSubmit}
                  className="space-y-3 rounded-lg border border-primary/25 bg-primary/[0.02] p-4"
                >
                  <div className="text-xs font-semibold text-foreground">
                    Formulir Input Kejadian Banjir (Ber-Audit)
                  </div>
                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    <div className="sm:col-span-2">
                      <label
                        htmlFor="ev-title"
                        className="mb-1 block text-[11px] text-muted-foreground"
                      >
                        Judul Kejadian *
                      </label>
                      <input
                        id="ev-title"
                        type="text"
                        required
                        minLength={3}
                        value={evTitle}
                        onChange={(e) => setEvTitle(e.target.value)}
                        placeholder="Mis. Genangan Permukiman Desa Karangligar, Telukjambe Barat"
                        className="h-8 w-full rounded-md border border-border bg-background px-2.5 text-xs"
                      />
                    </div>
                    <div>
                      <label
                        htmlFor="ev-date"
                        className="mb-1 block text-[11px] text-muted-foreground"
                      >
                        Tanggal Kejadian *
                      </label>
                      <input
                        id="ev-date"
                        type="date"
                        required
                        value={evDate}
                        onChange={(e) => setEvDate(e.target.value)}
                        className="h-8 w-full rounded-md border border-border bg-background px-2.5 text-xs"
                      />
                    </div>

                    <div>
                      <label
                        htmlFor="ev-precision"
                        className="mb-1 block text-[11px] text-muted-foreground"
                      >
                        Presisi Lokasi *
                      </label>
                      <select
                        id="ev-precision"
                        value={evPrecision}
                        onChange={(e) =>
                          setEvPrecision(
                            e.target.value as
                              | "exact"
                              | "approximate"
                              | "street"
                              | "village"
                              | "district"
                              | "regency",
                          )
                        }
                        className="h-8 w-full rounded-md border border-border bg-background px-2 text-xs"
                      >
                        <option value="exact">Titik Presisi (exact, buffer &lt;=100 m)</option>
                        <option value="street">Ruas Jalan / RT (street, buffer &lt;=100 m)</option>
                        <option value="approximate">Perkiraan (approximate, &lt;=250 m)</option>
                        <option value="village">Tingkat Desa (konteks desa)</option>
                        <option value="district">Tingkat Kecamatan (tidak auto-konfirmasi)</option>
                        <option value="regency">
                          Tingkat Kabupaten (DIBI, tidak auto-konfirmasi)
                        </option>
                      </select>
                    </div>

                    <div>
                      <label
                        htmlFor="ev-lon"
                        className="mb-1 block text-[11px] text-muted-foreground"
                      >
                        Bujur (Lon, opsional bila pilih desa)
                      </label>
                      <input
                        id="ev-lon"
                        type="text"
                        value={evLon}
                        onChange={(e) => setEvLon(e.target.value)}
                        placeholder="107.2650"
                        className="h-8 w-full rounded-md border border-border bg-background px-2.5 text-xs tabular-nums"
                      />
                    </div>

                    <div>
                      <label
                        htmlFor="ev-lat"
                        className="mb-1 block text-[11px] text-muted-foreground"
                      >
                        Lintang (Lat, opsional bila pilih desa)
                      </label>
                      <input
                        id="ev-lat"
                        type="text"
                        value={evLat}
                        onChange={(e) => setEvLat(e.target.value)}
                        placeholder="-6.3220"
                        className="h-8 w-full rounded-md border border-border bg-background px-2.5 text-xs tabular-nums"
                      />
                    </div>

                    <div>
                      <label
                        htmlFor="ev-area"
                        className="mb-1 block text-[11px] text-muted-foreground"
                      >
                        Wilayah Administrasi (Opsional)
                      </label>
                      <select
                        id="ev-area"
                        value={evAreaId}
                        onChange={(e) => setEvAreaId(e.target.value)}
                        className="h-8 w-full rounded-md border border-border bg-background px-2 text-xs"
                      >
                        <option value="">— Otomatis dari koordinat —</option>
                        {(villagesRes?.data ?? []).map((v) => (
                          <option key={v.id} value={v.id}>
                            Desa {v.name} ({v.parent_name ?? "Karawang"})
                          </option>
                        ))}
                      </select>
                    </div>

                    <div>
                      <label
                        htmlFor="ev-source-type"
                        className="mb-1 block text-[11px] text-muted-foreground"
                      >
                        Sumber Laporan *
                      </label>
                      <select
                        id="ev-source-type"
                        value={evSourceType}
                        onChange={(e) =>
                          setEvSourceType(
                            e.target.value as
                              | "bpbd"
                              | "bnpb"
                              | "pemda"
                              | "field_survey"
                              | "news_media"
                              | "community"
                              | "other",
                          )
                        }
                        className="h-8 w-full rounded-md border border-border bg-background px-2 text-xs"
                      >
                        <option value="bpbd">BPBD Karawang</option>
                        <option value="bnpb">BNPB DIBI</option>
                        <option value="field_survey">Survei Lapangan</option>
                        <option value="pemda">Pemerintah Daerah</option>
                        <option value="news_media">Media Berita</option>
                        <option value="community">Laporan Masyarakat</option>
                        <option value="other">Lainnya</option>
                      </select>
                    </div>

                    <div>
                      <label
                        htmlFor="ev-source-ref"
                        className="mb-1 block text-[11px] text-muted-foreground"
                      >
                        Rujukan / Nomor Laporan *
                      </label>
                      <input
                        id="ev-source-ref"
                        type="text"
                        required
                        minLength={2}
                        value={evSourceRef}
                        onChange={(e) => setEvSourceRef(e.target.value)}
                        placeholder="Mis. Laporan Lapangan BPBD No. ..."
                        className="h-8 w-full rounded-md border border-border bg-background px-2.5 text-xs"
                      />
                    </div>

                    <div>
                      <label
                        htmlFor="ev-depth-cm"
                        className="mb-1 block text-[11px] text-muted-foreground"
                      >
                        Kedalaman Dilaporkan (cm, opsional)
                      </label>
                      <input
                        id="ev-depth-cm"
                        type="number"
                        min={0}
                        max={1000}
                        value={evDepthCm}
                        onChange={(e) => setEvDepthCm(e.target.value)}
                        placeholder="Hanya jika disebut sumber"
                        className="h-8 w-full rounded-md border border-border bg-background px-2.5 text-xs tabular-nums"
                      />
                    </div>

                    <div>
                      <label
                        htmlFor="ev-verification"
                        className="mb-1 block text-[11px] text-muted-foreground"
                      >
                        Status Verifikasi
                      </label>
                      <select
                        id="ev-verification"
                        value={evVerification}
                        onChange={(e) =>
                          setEvVerification(e.target.value as "unverified" | "verified")
                        }
                        className="h-8 w-full rounded-md border border-border bg-background px-2 text-xs"
                      >
                        <option value="verified">Terverifikasi</option>
                        <option value="unverified">Belum diverifikasi</option>
                      </select>
                    </div>
                  </div>

                  {evFeedback && (
                    <div
                      role={evFeedback.kind === "err" ? "alert" : "status"}
                      aria-live="polite"
                      className={`flex items-start gap-1.5 rounded-md px-2.5 py-2 text-xs ${
                        evFeedback.kind === "ok"
                          ? "bg-success/10 text-success"
                          : "bg-danger/10 text-danger"
                      }`}
                    >
                      {evFeedback.kind === "ok" ? (
                        <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                      ) : (
                        <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                      )}
                      <span>{evFeedback.message}</span>
                    </div>
                  )}

                  <Button
                    type="submit"
                    size="sm"
                    className="h-8 text-xs"
                    disabled={createEventMutation.isPending}
                  >
                    {createEventMutation.isPending ? "Menyimpan..." : "Simpan & Tautkan Kejadian"}
                  </Button>
                </form>
              )}

              {eventsLoading ? (
                <DataStateBoundary state="loading" title="Memuat catatan kejadian banjir..." />
              ) : eventsError ? (
                <DataStateBoundary
                  state="error"
                  title="Gagal memuat catatan kejadian banjir"
                  onRetry={() => void refetchEvents()}
                />
              ) : !eventsRes || eventsRes.data.length === 0 ? (
                <DataStateBoundary
                  state="unavailable"
                  title="Belum ada catatan kejadian banjir (PD-13)"
                  description="Belum ada rekap BNPB DIBI atau laporan lapangan BPBD yang diimpor. Analis/operator dapat mencatat kejadian secara manual melalui tombol di atas agar bukti E2 tertaut ke titik rawan."
                  requiredData="Ekspor CSV BNPB DIBI / laporan resmi BPBD Karawang atau input manual analis."
                />
              ) : (
                <div className="space-y-2">
                  {eventsRes.data.map((ev) => (
                    <div
                      key={ev.id}
                      className="flex flex-wrap items-start justify-between gap-2 rounded-lg border border-border p-3 text-xs"
                    >
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-semibold text-foreground">{ev.title}</span>
                          <StatusBadge status={ev.verification_status} domain="review" />
                          <Badge variant="outline" className="text-[10px]">
                            Presisi: {ev.location_precision}
                          </Badge>
                        </div>
                        <div className="text-[11px] text-muted-foreground">
                          {formatEventDateByPrecision(ev.event_start, ev.time_precision)} · Sumber:{" "}
                          {ev.source_type.toUpperCase()} ({ev.source_reference})
                          {ev.reported_depth_cm !== null
                            ? ` · Kedalaman dilaporkan: ${ev.reported_depth_cm} cm`
                            : ""}
                        </div>
                        {ev.area_names.length > 0 && (
                          <div className="text-[11px] text-muted-foreground">
                            Wilayah: {ev.area_names.slice(0, 4).join(", ")}
                          </div>
                        )}
                      </div>
                      <Badge variant="secondary" className="tabular-nums text-[11px]">
                        {ev.linked_hotspot_count} titik rawan tertaut
                      </Badge>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      <SourceFootnote
        source="Gabungan data resmi Pemkab Karawang/BIG/RTRW 2025/BPBD (batas desa, sungai/irigasi/drainase, Sempadan Sungai K09B, konteks sawah/tambak, DEMNAS Resmi BIG 8 m + HAND Internal, 301 kejadian banjir) & data satelit/publik (Sentinel-1 2017-2025, Open Buildings v3, WorldPop 100 m, pelengkap OSM)."
        period="Arsip Sentinel-1 9 tahun (2017-2025 · 1.123 akuisisi) & arsip BPBD 2023-2025"
        limitations="Titik rawan genangan adalah indikasi berbasis bukti historis, bukan probabilitas banjir, bukan peta resmi BPBD, dan tidak memuat prediksi kedalaman atau lead time."
      />
    </div>
  );
}
