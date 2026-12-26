"use client";

import Link from "next/link";
import { useState } from "react";
import {
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Download,
  Loader2,
  MapPin,
  RotateCcw,
  Search,
  Trash2,
  X,
} from "lucide-react";

import { DataStateBoundary } from "@/components/feedback/data-state-boundary";
import { PageHeader } from "@/components/layout/page-header";
import { Button } from "@/components/ui/button";
import {
  CRITICAL_FACILITIES_LAYER_SLUG,
  FACILITY_TYPE_DISPLAY,
} from "@/features/map/facility-filters";
import { ApiProblemError } from "@/lib/api/client";
import {
  useBulkVerifyFacilities,
  useCurrentUser,
  useDeactivateFacility,
  useFacilities,
  useVerifyFacility,
} from "@/lib/api/queries";
import type { FacilityItem } from "@/lib/api/types";
import { formatNumberId, formatWibDateTime } from "@/lib/format";

const PAGE_SIZE = 50;

const FACILITY_TYPE_OPTIONS = Object.entries(FACILITY_TYPE_DISPLAY).map(([value, meta]) => ({
  value,
  label: meta.label,
}));

function getErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiProblemError) {
    return err.problem.detail || err.message;
  }
  if (err instanceof Error && err.message) {
    return err.message;
  }
  return fallback;
}

function buildFacilityMapLink(item: FacilityItem): string | null {
  if (item.lon === null || item.lat === null) {
    return null;
  }
  const pad = 0.004;
  const bbox = `${(item.lon - pad).toFixed(5)},${(item.lat - pad).toFixed(5)},${(item.lon + pad).toFixed(5)},${(item.lat + pad).toFixed(5)}`;
  return `/map?bbox=${encodeURIComponent(bbox)}&layers=${encodeURIComponent(CRITICAL_FACILITIES_LAYER_SLUG)}&focusLayer=${encodeURIComponent(CRITICAL_FACILITIES_LAYER_SLUG)}&focusId=${encodeURIComponent(item.id)}`;
}

export function FacilitiesQueuePageView() {
  const { data: user } = useCurrentUser();
  const canManageData = Boolean(user?.permissions.includes("manage_data"));

  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState<"unverified" | "verified" | "">("unverified");
  const [withinRegionOnly, setWithinRegionOnly] = useState(true);
  const [page, setPage] = useState(0);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [bulkNote, setBulkNote] = useState("");
  const [confirmDeactivateId, setConfirmDeactivateId] = useState<string | null>(null);
  const [banner, setBanner] = useState<{ kind: "ok" | "error"; text: string } | null>(null);

  const { data, isLoading, isError, refetch } = useFacilities({
    q: search,
    facility_type: typeFilter || undefined,
    verification_status: statusFilter,
    within_region: withinRegionOnly,
    limit: PAGE_SIZE,
    offset: page * PAGE_SIZE,
  });

  const bulkVerifyMutation = useBulkVerifyFacilities();
  const verifyMutation = useVerifyFacility();
  const deactivateMutation = useDeactivateFacility();

  const items = data?.data ?? [];
  const total = data?.meta.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  const visibleIds = items.map((item) => item.id);
  const allVisibleSelected =
    visibleIds.length > 0 && visibleIds.every((id) => selectedIds.includes(id));

  const toggleSelectAll = () => {
    if (allVisibleSelected) {
      setSelectedIds((prev) => prev.filter((id) => !visibleIds.includes(id)));
    } else {
      setSelectedIds((prev) => Array.from(new Set([...prev, ...visibleIds])));
    }
  };

  const toggleSelectOne = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((entry) => entry !== id) : [...prev, id],
    );
  };

  const handleBulkVerify = async (nextStatus: "verified" | "unverified") => {
    if (selectedIds.length === 0) {
      return;
    }
    setBanner(null);
    try {
      const res = await bulkVerifyMutation.mutateAsync({
        facility_ids: selectedIds,
        verification_status: nextStatus,
        verification_note: bulkNote.trim() || null,
      });
      setSelectedIds([]);
      setBulkNote("");
      setBanner({
        kind: "ok",
        text: `${res.updated_count} fasilitas berhasil diubah menjadi ${
          nextStatus === "verified" ? "Terverifikasi" : "Belum diverifikasi"
        }.`,
      });
    } catch (err) {
      setBanner({
        kind: "error",
        text: getErrorMessage(err, "Gagal memproses verifikasi massal."),
      });
    }
  };

  const handleSingleVerify = async (item: FacilityItem, nextStatus: "verified" | "unverified") => {
    setBanner(null);
    try {
      await verifyMutation.mutateAsync({
        id: item.id,
        payload: { verification_status: nextStatus },
      });
      setSelectedIds((prev) => prev.filter((id) => id !== item.id));
      setBanner({
        kind: "ok",
        text: `Fasilitas "${item.name ?? item.facility_type}" ditandai ${
          nextStatus === "verified" ? "Terverifikasi" : "Belum diverifikasi"
        }.`,
      });
    } catch (err) {
      setBanner({
        kind: "error",
        text: getErrorMessage(err, "Gagal memperbarui status fasilitas."),
      });
    }
  };

  const handleDeactivate = async (item: FacilityItem) => {
    setBanner(null);
    try {
      await deactivateMutation.mutateAsync({ id: item.id });
      setConfirmDeactivateId(null);
      setSelectedIds((prev) => prev.filter((id) => id !== item.id));
      setBanner({
        kind: "ok",
        text: `Fasilitas "${item.name ?? item.facility_type}" dinonaktifkan dari peta aktif.`,
      });
    } catch (err) {
      setBanner({
        kind: "error",
        text: getErrorMessage(err, "Gagal menonaktifkan fasilitas."),
      });
    }
  };

  const resetToFirstPage = (updater: () => void) => {
    updater();
    setPage(0);
    setSelectedIds([]);
  };

  const buildExportHref = (fmt: "csv" | "geojson") => {
    const p = new URLSearchParams({ format: fmt });
    if (search.trim()) p.set("q", search.trim());
    if (typeFilter) p.set("facility_type", typeFilter);
    if (statusFilter) p.set("verification_status", statusFilter);
    if (withinRegionOnly) p.set("within_region", "true");
    return `/api/v1/exports/facilities?${p.toString()}`;
  };

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-5 px-4 py-5 sm:px-6">
      <PageHeader
        title="Antrean Verifikasi Fasilitas"
        description="Kelola dan verifikasi massal titik fasilitas penting (RS, puskesmas, klinik, sekolah, kantor, titik evakuasi) Kabupaten Karawang."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button asChild variant="outline" size="sm" className="gap-1.5">
              <a href={buildExportHref("csv")} download>
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                <span>CSV</span>
              </a>
            </Button>
            <Button asChild variant="outline" size="sm" className="gap-1.5">
              <a href={buildExportHref("geojson")} download>
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                <span>GeoJSON</span>
              </a>
            </Button>
            <Button asChild variant="outline" size="sm" className="gap-1.5">
              <Link href="/map">
                <MapPin className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Buka di Peta</span>
              </Link>
            </Button>
            {!user && (
              <Button asChild size="sm">
                <Link href="/login">Masuk untuk Verifikasi</Link>
              </Button>
            )}
          </div>
        }
      />

      {banner && (
        <div
          role="status"
          aria-live="polite"
          className={`flex items-center justify-between gap-2 rounded-lg border px-3.5 py-2.5 text-xs ${
            banner.kind === "error"
              ? "border-destructive/30 bg-destructive/5 text-destructive"
              : "border-success/30 bg-success/5 text-success"
          }`}
        >
          <span>{banner.text}</span>
          <button
            type="button"
            onClick={() => setBanner(null)}
            aria-label="Tutup pemberitahuan"
            className="cursor-pointer rounded p-0.5 hover:bg-background/60"
          >
            <X className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        </div>
      )}

      <div className="flex flex-wrap items-end gap-3 rounded-lg border border-border/80 bg-surface/50 p-3">
        <div className="min-w-[220px] flex-1 space-y-1">
          <label htmlFor="fac-search" className="block text-[11px] font-medium text-muted-foreground">
            Cari nama fasilitas, desa, atau ID OSM
          </label>
          <div className="relative">
            <Search
              className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-foreground"
              aria-hidden="true"
            />
            <input
              id="fac-search"
              type="search"
              value={search}
              onChange={(e) => resetToFirstPage(() => setSearch(e.target.value))}
              placeholder="Contoh: Klinik Griya Medika, Kondangjaya..."
              className="h-8 w-full rounded-md border border-border bg-background pl-8 pr-2.5 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
            />
          </div>
        </div>

        <div className="w-44 space-y-1">
          <label htmlFor="fac-type" className="block text-[11px] font-medium text-muted-foreground">
            Jenis Fasilitas
          </label>
          <select
            id="fac-type"
            value={typeFilter}
            onChange={(e) => resetToFirstPage(() => setTypeFilter(e.target.value))}
            className="h-8 w-full cursor-pointer rounded-md border border-border bg-background px-2 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
          >
            <option value="">Semua jenis</option>
            {FACILITY_TYPE_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        <div className="w-44 space-y-1">
          <label htmlFor="fac-status" className="block text-[11px] font-medium text-muted-foreground">
            Status Verifikasi
          </label>
          <select
            id="fac-status"
            value={statusFilter}
            onChange={(e) =>
              resetToFirstPage(() =>
                setStatusFilter(e.target.value as "unverified" | "verified" | ""),
              )
            }
            className="h-8 w-full cursor-pointer rounded-md border border-border bg-background px-2 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
          >
            <option value="unverified">Belum diverifikasi</option>
            <option value="verified">Terverifikasi</option>
            <option value="">Semua status</option>
          </select>
        </div>

        <label className="inline-flex h-8 cursor-pointer items-center gap-2 rounded-md border border-border bg-background px-2.5 text-xs text-foreground">
          <input
            type="checkbox"
            checked={withinRegionOnly}
            onChange={(e) => resetToFirstPage(() => setWithinRegionOnly(e.target.checked))}
            className="h-3.5 w-3.5 accent-primary"
          />
          <span>Dalam Kab. Karawang</span>
        </label>

        <div className="ml-auto text-right text-xs text-muted-foreground tabular-nums">
          Total <strong className="text-foreground">{formatNumberId(total)}</strong> fasilitas
        </div>
      </div>

      {canManageData && selectedIds.length > 0 && (
        <div className="flex flex-wrap items-center gap-2.5 rounded-lg border border-primary/35 bg-primary/5 px-3.5 py-2.5 text-xs">
          <span className="font-semibold text-foreground tabular-nums">
            {selectedIds.length} fasilitas dipilih
          </span>
          <label htmlFor="bulk-verify-note" className="sr-only">
            Catatan verifikasi massal
          </label>
          <input
            id="bulk-verify-note"
            type="text"
            maxLength={500}
            value={bulkNote}
            onChange={(e) => setBulkNote(e.target.value)}
            placeholder="Catatan verifikasi massal (opsional)..."
            className="h-7 min-w-[200px] flex-1 rounded-md border border-border bg-background px-2.5 text-xs text-foreground outline-none focus:border-primary"
          />
          <Button
            type="button"
            size="sm"
            className="h-7 gap-1 text-xs"
            disabled={bulkVerifyMutation.isPending}
            onClick={() => void handleBulkVerify("verified")}
          >
            {bulkVerifyMutation.isPending ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
            ) : (
              <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            Verifikasi Terpilih
          </Button>
          <Button
            type="button"
            size="sm"
            variant="outline"
            className="h-7 gap-1 text-xs"
            disabled={bulkVerifyMutation.isPending}
            onClick={() => void handleBulkVerify("unverified")}
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            Batalkan
          </Button>
          <Button
            type="button"
            size="sm"
            variant="ghost"
            className="h-7 px-2 text-xs"
            onClick={() => setSelectedIds([])}
          >
            Bersihkan
          </Button>
        </div>
      )}

      {isLoading ? (
        <DataStateBoundary
          state="loading"
          title="Memuat daftar fasilitas"
          description="Mengambil data fasilitas penting dari PostGIS."
        />
      ) : isError ? (
        <DataStateBoundary
          state="error"
          title="Gagal memuat fasilitas"
          description="Terjadi kendala saat mengambil daftar fasilitas penting."
          onRetry={() => void refetch()}
        />
      ) : items.length === 0 ? (
        <DataStateBoundary
          state="empty"
          title="Tidak ada fasilitas yang cocok"
          description="Coba ubah filter status verifikasi, jenis fasilitas, atau kata kunci pencarian."
        />
      ) : (
        <>
          <div className="overflow-x-auto rounded-lg border border-border/80 bg-background">
            <table className="w-full min-w-[760px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-border bg-surface/70 text-[11px] font-medium text-muted-foreground">
                  {canManageData && (
                    <th className="w-10 px-3 py-2.5">
                      <input
                        type="checkbox"
                        checked={allVisibleSelected}
                        onChange={toggleSelectAll}
                        aria-label="Pilih semua fasilitas di halaman ini"
                        className="h-3.5 w-3.5 cursor-pointer accent-primary"
                      />
                    </th>
                  )}
                  <th className="px-3 py-2.5">Fasilitas</th>
                  <th className="px-3 py-2.5">Jenis</th>
                  <th className="px-3 py-2.5">Desa / Kelurahan</th>
                  <th className="px-3 py-2.5">Status &amp; Audit</th>
                  <th className="px-3.5 py-2.5 text-right">Aksi</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/70">
                {items.map((item) => {
                  const typeMeta = FACILITY_TYPE_DISPLAY[item.facility_type] ?? {
                    label: item.facility_type,
                    color: "#64748B",
                  };
                  const verified = item.verification_status === "verified";
                  const mapHref = buildFacilityMapLink(item);
                  const isSelected = selectedIds.includes(item.id);
                  const isConfirming = confirmDeactivateId === item.id;

                  return (
                    <tr
                      key={item.id}
                      className={isSelected ? "bg-primary/5" : "hover:bg-surface/40"}
                    >
                      {canManageData && (
                        <td className="px-3 py-2.5 align-top">
                          <input
                            type="checkbox"
                            checked={isSelected}
                            onChange={() => toggleSelectOne(item.id)}
                            aria-label={`Pilih ${item.name ?? item.facility_type}`}
                            className="mt-0.5 h-3.5 w-3.5 cursor-pointer accent-primary"
                          />
                        </td>
                      )}

                      <td className="max-w-xs px-3 py-2.5 align-top">
                        <div className="font-medium text-foreground">
                          {item.name?.trim() ? item.name : `${typeMeta.label} (tanpa nama)`}
                        </div>
                        {item.source_feature_id && (
                          <div className="mt-0.5 font-mono text-[10.5px] text-muted-foreground">
                            {item.source_feature_id}
                          </div>
                        )}
                      </td>

                      <td className="whitespace-nowrap px-3 py-2.5 align-top">
                        <span className="inline-flex items-center gap-1.5 rounded-md border border-border/80 bg-surface px-2 py-0.5 text-[11px] font-medium text-foreground">
                          <span
                            aria-hidden="true"
                            className="h-2 w-2 rounded-full"
                            style={{ backgroundColor: typeMeta.color }}
                          />
                          {typeMeta.label}
                        </span>
                      </td>

                      <td className="px-3 py-2.5 align-top text-foreground">
                        {item.admin_area_name ?? (
                          <span className="text-muted-foreground">Luar Kab. Karawang</span>
                        )}
                      </td>

                      <td className="px-3 py-2.5 align-top">
                        <span
                          className={`inline-block rounded-md px-2 py-0.5 text-[10.5px] font-medium ${
                            verified
                              ? "bg-success/10 text-success"
                              : "bg-muted text-muted-foreground"
                          }`}
                        >
                          {verified ? "Terverifikasi" : "Belum diverifikasi"}
                        </span>
                        {item.verified_by && (
                          <div className="mt-0.5 text-[10.5px] text-muted-foreground">
                            {item.verified_by}
                            {item.verified_at ? ` (${formatWibDateTime(item.verified_at)})` : ""}
                          </div>
                        )}
                        {item.verification_note && (
                          <div className="mt-0.5 text-[10.5px] text-muted-foreground">
                            {item.verification_note}
                          </div>
                        )}
                      </td>

                      <td className="whitespace-nowrap px-3.5 py-2.5 text-right align-top">
                        {isConfirming ? (
                          <div className="inline-flex items-center gap-1.5">
                            <Button
                              type="button"
                              size="sm"
                              variant="destructive"
                              className="h-7 px-2 text-[11px]"
                              disabled={deactivateMutation.isPending}
                              onClick={() => void handleDeactivate(item)}
                            >
                              Nonaktifkan
                            </Button>
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              className="h-7 px-2 text-[11px]"
                              onClick={() => setConfirmDeactivateId(null)}
                            >
                              Batal
                            </Button>
                          </div>
                        ) : (
                          <div className="inline-flex items-center justify-end gap-1">
                            {mapHref && (
                              <Button
                                asChild
                                size="sm"
                                variant="ghost"
                                className="h-7 gap-1 px-2 text-[11px]"
                                title="Lihat dan edit fasilitas di peta"
                              >
                                <Link href={mapHref}>
                                  <MapPin className="h-3.5 w-3.5" aria-hidden="true" />
                                  <span>Peta</span>
                                </Link>
                              </Button>
                            )}
                            {canManageData && (
                              <>
                                {!verified ? (
                                  <Button
                                    type="button"
                                    size="sm"
                                    variant="outline"
                                    className="h-7 gap-1 px-2 text-[11px]"
                                    disabled={verifyMutation.isPending}
                                    onClick={() => void handleSingleVerify(item, "verified")}
                                  >
                                    <CheckCircle2
                                      className="h-3.5 w-3.5 text-success"
                                      aria-hidden="true"
                                    />
                                    <span>Verifikasi</span>
                                  </Button>
                                ) : (
                                  <Button
                                    type="button"
                                    size="icon"
                                    variant="ghost"
                                    className="h-7 w-7 text-muted-foreground"
                                    disabled={verifyMutation.isPending}
                                    onClick={() => void handleSingleVerify(item, "unverified")}
                                    aria-label="Batalkan verifikasi fasilitas"
                                    title="Kembalikan ke belum diverifikasi"
                                  >
                                    <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                                  </Button>
                                )}
                                <Button
                                  type="button"
                                  size="icon"
                                  variant="ghost"
                                  className="h-7 w-7 text-muted-foreground hover:bg-destructive/10 hover:text-destructive"
                                  onClick={() => setConfirmDeactivateId(item.id)}
                                  aria-label={`Nonaktifkan ${item.name ?? item.facility_type}`}
                                  title="Nonaktifkan fasilitas"
                                >
                                  <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                                </Button>
                              </>
                            )}
                          </div>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="flex items-center justify-between gap-3 text-xs text-muted-foreground">
            <span className="tabular-nums">
              Halaman <strong className="text-foreground">{page + 1}</strong> dari{" "}
              <strong className="text-foreground">{totalPages}</strong>
            </span>
            <div className="flex items-center gap-1.5">
              <Button
                type="button"
                size="sm"
                variant="outline"
                className="h-8 gap-1 px-2.5 text-xs"
                disabled={page === 0}
                onClick={() => setPage((p) => Math.max(0, p - 1))}
              >
                <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Sebelumnya</span>
              </Button>
              <Button
                type="button"
                size="sm"
                variant="outline"
                className="h-8 gap-1 px-2.5 text-xs"
                disabled={page + 1 >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages - 1, p + 1))}
              >
                <span>Berikutnya</span>
                <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
