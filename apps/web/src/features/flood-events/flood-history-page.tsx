"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  CheckCircle2,
  Download,
  Loader2,
  MapPin,
  Pencil,
  Plus,
  RotateCcw,
  Search,
  Trash2,
  X,
} from "lucide-react";

import { DataStateBoundary } from "@/components/feedback/data-state-boundary";
import { PageHeader } from "@/components/layout/page-header";
import { Button } from "@/components/ui/button";
import {
  EVENT_SOURCE_OPTIONS,
  EVENT_STATUS_META,
  LOCATION_PRECISION_OPTIONS,
  getEventStatusMeta,
} from "@/features/map/flood-event-inspector-card";
import { ApiProblemError } from "@/lib/api/client";
import {
  useCreateFloodEvent,
  useCurrentUser,
  useDeleteFloodEvent,
  useFloodEvents,
  useUpdateFloodEvent,
  useVerifyFloodEvent,
} from "@/lib/api/queries";
import type { FloodEventItem } from "@/lib/api/types";
import { formatEventDateByPrecision, formatNumberId } from "@/lib/format";

function getErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiProblemError) {
    return err.problem.detail || err.message;
  }
  if (err instanceof Error && err.message) {
    return err.message;
  }
  return fallback;
}

function buildMapLink(centroid: [number, number] | null, eventId: string): string | null {
  if (!centroid) {
    return null;
  }
  const [lon, lat] = centroid;
  const pad = 0.008;
  const bbox = `${(lon - pad).toFixed(5)},${(lat - pad).toFixed(5)},${(lon + pad).toFixed(5)},${(lat + pad).toFixed(5)}`;
  return `/map?bbox=${encodeURIComponent(bbox)}&layers=${encodeURIComponent("karawang-flood-events,karawang-inundation-hotspots")}&focusLayer=karawang-flood-events&focusId=${encodeURIComponent(eventId)}`;
}

interface EventFormModalProps {
  initial: FloodEventItem | null;
  onClose: () => void;
  onSaved: (message: string) => void;
}

function EventFormModal({ initial, onClose, onSaved }: EventFormModalProps) {
  const createMutation = useCreateFloodEvent();
  const updateMutation = useUpdateFloodEvent();
  const isEdit = initial !== null;

  const [title, setTitle] = useState(initial?.title ?? "");
  const [date, setDate] = useState(
    initial?.event_start ? initial.event_start.slice(0, 10) : new Date().toISOString().slice(0, 10),
  );
  const [depthCm, setDepthCm] = useState(
    initial?.reported_depth_cm !== null && initial?.reported_depth_cm !== undefined
      ? String(initial.reported_depth_cm)
      : "",
  );
  const [locationPrecision, setLocationPrecision] = useState(
    initial?.location_precision ?? "exact",
  );
  const [lat, setLat] = useState(
    initial?.centroid ? String(initial.centroid[1]) : "-6.30500",
  );
  const [lon, setLon] = useState(
    initial?.centroid ? String(initial.centroid[0]) : "107.30500",
  );
  const [sourceType, setSourceType] = useState(initial?.source_type ?? "field_survey");
  const [sourceRef, setSourceRef] = useState(
    initial?.source_reference ?? "Survei lapangan petugas",
  );
  const [locationDesc, setLocationDesc] = useState(initial?.location_description ?? "");
  const [status, setStatus] = useState(initial?.verification_status ?? "verified");
  const [note, setNote] = useState(initial?.verification_note ?? "");
  const [errorText, setErrorText] = useState<string | null>(null);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  const isBusy = createMutation.isPending || updateMutation.isPending;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmedTitle = title.trim();
    if (trimmedTitle.length < 3) {
      setErrorText("Judul kejadian minimal 3 karakter.");
      return;
    }
    const parsedLon = Number(lon);
    const parsedLat = Number(lat);
    if (!Number.isFinite(parsedLon) || !Number.isFinite(parsedLat)) {
      setErrorText("Koordinat lintang dan bujur harus berupa angka yang valid.");
      return;
    }
    const parsedDepth = depthCm.trim() ? Number(depthCm) : null;
    if (parsedDepth !== null && (!Number.isFinite(parsedDepth) || parsedDepth < 0)) {
      setErrorText("Kedalaman harus berupa angka positif (cm).");
      return;
    }

    setErrorText(null);
    try {
      if (isEdit && initial) {
        await updateMutation.mutateAsync({
          id: initial.id,
          payload: {
            title: trimmedTitle,
            event_start: `${date}T00:00:00+07:00`,
            location_precision: locationPrecision as
              | "exact"
              | "approximate"
              | "street"
              | "village"
              | "district"
              | "regency",
            lon: parsedLon,
            lat: parsedLat,
            location_description: locationDesc.trim() || null,
            source_type: sourceType as
              | "bpbd"
              | "bnpb"
              | "pemda"
              | "field_survey"
              | "news_media"
              | "community"
              | "other",
            source_reference: sourceRef.trim() || "Input manual",
            reported_depth_cm: parsedDepth,
            verification_status: status as
              | "unverified"
              | "under_review"
              | "verified"
              | "rejected",
            verification_note: note.trim(),
          },
        });
        onSaved("Perubahan kejadian banjir berhasil disimpan.");
      } else {
        await createMutation.mutateAsync({
          title: trimmedTitle,
          event_start: `${date}T00:00:00+07:00`,
          time_precision: "date",
          location_precision: locationPrecision as
            | "exact"
            | "approximate"
            | "street"
            | "village"
            | "district"
            | "regency",
          lon: parsedLon,
          lat: parsedLat,
          location_description: locationDesc.trim() || null,
          source_type: sourceType as
            | "bpbd"
            | "bnpb"
            | "pemda"
            | "field_survey"
            | "news_media"
            | "community"
            | "other",
          source_reference: sourceRef.trim() || "Input manual",
          reported_depth_cm: parsedDepth,
          verification_status: status as
            | "unverified"
            | "under_review"
            | "verified"
            | "rejected",
        });
        onSaved("Kejadian banjir baru berhasil ditambahkan.");
      }
      onClose();
    } catch (err) {
      setErrorText(getErrorMessage(err, "Gagal menyimpan data kejadian banjir."));
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="event-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget && !isBusy) {
          onClose();
        }
      }}
    >
      <div className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-xl border border-border bg-background p-5 shadow-lg">
        <div className="flex items-start justify-between gap-3 border-b border-border/70 pb-3">
          <div>
            <h2 id="event-modal-title" className="text-base font-semibold text-foreground">
              {isEdit ? "Edit Kejadian Banjir" : "Tambah Kejadian Banjir"}
            </h2>
            <p className="mt-0.5 text-xs text-muted-foreground">
              Tautan bukti E2 ke Titik Rawan Genangan akan dihitung ulang otomatis setelah simpan.
            </p>
          </div>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            onClick={onClose}
            disabled={isBusy}
            aria-label="Tutup dialog"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </Button>
        </div>

        <form onSubmit={(e) => void handleSubmit(e)} className="mt-4 space-y-3 text-xs">
          <div className="space-y-1">
            <label htmlFor="modal-ev-title" className="block font-medium text-foreground">
              Judul Kejadian
            </label>
            <input
              id="modal-ev-title"
              type="text"
              required
              minLength={3}
              maxLength={240}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Contoh: Banjir luapan Citarum Desa Karangligar"
              className="h-9 w-full rounded-md border border-border bg-background px-3 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
            />
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="space-y-1">
              <label htmlFor="modal-ev-date" className="block font-medium text-foreground">
                Tanggal Kejadian
              </label>
              <input
                id="modal-ev-date"
                type="date"
                required
                value={date}
                onChange={(e) => setDate(e.target.value)}
                className="h-9 w-full rounded-md border border-border bg-background px-2.5 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="modal-ev-depth" className="block font-medium text-foreground">
                Kedalaman Dilaporkan (cm)
              </label>
              <input
                id="modal-ev-depth"
                type="number"
                min={0}
                max={1000}
                step="any"
                value={depthCm}
                onChange={(e) => setDepthCm(e.target.value)}
                placeholder="Opsional, misal 60"
                className="h-9 w-full rounded-md border border-border bg-background px-2.5 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="space-y-1">
              <label htmlFor="modal-ev-lat" className="block font-medium text-foreground">
                Lintang (Latitude)
              </label>
              <input
                id="modal-ev-lat"
                type="number"
                step="any"
                required
                value={lat}
                onChange={(e) => setLat(e.target.value)}
                className="h-9 w-full rounded-md border border-border bg-background px-2.5 font-mono text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="modal-ev-lon" className="block font-medium text-foreground">
                Bujur (Longitude)
              </label>
              <input
                id="modal-ev-lon"
                type="number"
                step="any"
                required
                value={lon}
                onChange={(e) => setLon(e.target.value)}
                className="h-9 w-full rounded-md border border-border bg-background px-2.5 font-mono text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="space-y-1">
              <label htmlFor="modal-ev-precision" className="block font-medium text-foreground">
                Presisi Lokasi
              </label>
              <select
                id="modal-ev-precision"
                value={locationPrecision}
                onChange={(e) => setLocationPrecision(e.target.value)}
                className="h-9 w-full cursor-pointer rounded-md border border-border bg-background px-2.5 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
              >
                {LOCATION_PRECISION_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1">
              <label htmlFor="modal-ev-status" className="block font-medium text-foreground">
                Status Verifikasi
              </label>
              <select
                id="modal-ev-status"
                value={status}
                onChange={(e) => setStatus(e.target.value)}
                className="h-9 w-full cursor-pointer rounded-md border border-border bg-background px-2.5 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
              >
                <option value="verified">Terverifikasi</option>
                <option value="under_review">Sedang direview</option>
                <option value="unverified">Belum diverifikasi</option>
                <option value="rejected">Ditolak</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="space-y-1">
              <label htmlFor="modal-ev-source" className="block font-medium text-foreground">
                Jenis Sumber
              </label>
              <select
                id="modal-ev-source"
                value={sourceType}
                onChange={(e) => setSourceType(e.target.value)}
                className="h-9 w-full cursor-pointer rounded-md border border-border bg-background px-2.5 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
              >
                {EVENT_SOURCE_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1">
              <label htmlFor="modal-ev-ref" className="block font-medium text-foreground">
                Rujukan Sumber
              </label>
              <input
                id="modal-ev-ref"
                type="text"
                required
                minLength={2}
                maxLength={300}
                value={sourceRef}
                onChange={(e) => setSourceRef(e.target.value)}
                className="h-9 w-full rounded-md border border-border bg-background px-2.5 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
              />
            </div>
          </div>

          <div className="space-y-1">
            <label htmlFor="modal-ev-locdesc" className="block font-medium text-foreground">
              Keterangan Lokasi (opsional)
            </label>
            <input
              id="modal-ev-locdesc"
              type="text"
              maxLength={400}
              value={locationDesc}
              onChange={(e) => setLocationDesc(e.target.value)}
              placeholder="Contoh: Dusun Pangasinan RT 02/RW 04"
              className="h-9 w-full rounded-md border border-border bg-background px-2.5 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
            />
          </div>

          {isEdit && (
            <div className="space-y-1">
              <label htmlFor="modal-ev-note" className="block font-medium text-foreground">
                Catatan Verifikasi (opsional)
              </label>
              <textarea
                id="modal-ev-note"
                rows={2}
                maxLength={500}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                className="w-full rounded-md border border-border bg-background px-2.5 py-1.5 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
              />
            </div>
          )}

          {errorText && (
            <p role="alert" className="rounded-md bg-destructive/10 px-3 py-2 text-xs text-destructive">
              {errorText}
            </p>
          )}

          <div className="flex items-center justify-end gap-2 border-t border-border/70 pt-3">
            <Button type="button" variant="outline" size="sm" onClick={onClose} disabled={isBusy}>
              Batal
            </Button>
            <Button type="submit" size="sm" disabled={isBusy}>
              {isBusy && <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" aria-hidden="true" />}
              {isEdit ? "Simpan Perubahan" : "Simpan Kejadian"}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}

export function FloodHistoryPageView() {
  const { data: user } = useCurrentUser();
  const canManageEvents = Boolean(user?.permissions.includes("manage_events"));

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [precisionFilter, setPrecisionFilter] = useState("");
  const [modalEvent, setModalEvent] = useState<{ open: boolean; item: FloodEventItem | null }>({
    open: false,
    item: null,
  });
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [banner, setBanner] = useState<{ kind: "ok" | "error"; text: string } | null>(null);

  const { data, isLoading, isError, refetch } = useFloodEvents({
    q: search,
    verification_status: statusFilter || undefined,
    location_precision: precisionFilter || undefined,
    limit: 100,
  });
  const verifyMutation = useVerifyFloodEvent();
  const deleteMutation = useDeleteFloodEvent();

  const items = data?.data ?? [];
  const total = data?.meta.total ?? 0;

  const handleQuickVerify = async (
    item: FloodEventItem,
    nextStatus: "verified" | "unverified",
  ) => {
    setBanner(null);
    try {
      await verifyMutation.mutateAsync({
        id: item.id,
        payload: { verification_status: nextStatus },
      });
      setBanner({
        kind: "ok",
        text: `Status "${item.title}" diperbarui menjadi ${EVENT_STATUS_META[nextStatus]?.label ?? nextStatus}.`,
      });
    } catch (err) {
      setBanner({
        kind: "error",
        text: getErrorMessage(err, "Gagal memperbarui status verifikasi."),
      });
    }
  };

  const handleDelete = async (item: FloodEventItem) => {
    setBanner(null);
    try {
      const res = await deleteMutation.mutateAsync({ id: item.id });
      setDeletingId(null);
      setBanner({
        kind: "ok",
        text: `Kejadian "${item.title}" dihapus (${res.recomputed_hotspot_count} hotspot terkait dihitung ulang).`,
      });
    } catch (err) {
      setBanner({
        kind: "error",
        text: getErrorMessage(err, "Gagal menghapus kejadian banjir."),
      });
    }
  };

  const buildExportHref = (fmt: "csv" | "geojson") => {
    const p = new URLSearchParams({ format: fmt });
    if (search.trim()) p.set("q", search.trim());
    if (statusFilter) p.set("verification_status", statusFilter);
    return `/api/v1/exports/flood-events?${p.toString()}`;
  };

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-5 px-4 py-5 sm:px-6">
      <PageHeader
        title="Histori Kejadian Banjir"
        description="Katalog arsip kejadian banjir BPBD Kabupaten Karawang dan input lapangan petugas untuk verifikasi bukti E2."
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
            {canManageEvents ? (
              <Button
                type="button"
                size="sm"
                className="gap-1.5"
                onClick={() => setModalEvent({ open: true, item: null })}
              >
                <Plus className="h-4 w-4" aria-hidden="true" />
                <span>Tambah Kejadian</span>
              </Button>
            ) : !user ? (
              <Button asChild variant="outline" size="sm">
                <Link href="/login">Masuk untuk Verifikasi / Edit</Link>
              </Button>
            ) : null}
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
          <label htmlFor="fh-search" className="block text-[11px] font-medium text-muted-foreground">
            Cari judul, desa, atau rujukan
          </label>
          <div className="relative">
            <Search
              className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-foreground"
              aria-hidden="true"
            />
            <input
              id="fh-search"
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Ketik nama desa, judul kejadian, atau sumber..."
              className="h-8 w-full rounded-md border border-border bg-background pl-8 pr-2.5 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
            />
          </div>
        </div>

        <div className="w-44 space-y-1">
          <label htmlFor="fh-status" className="block text-[11px] font-medium text-muted-foreground">
            Status Verifikasi
          </label>
          <select
            id="fh-status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="h-8 w-full cursor-pointer rounded-md border border-border bg-background px-2 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
          >
            <option value="">Semua status</option>
            <option value="verified">Terverifikasi</option>
            <option value="unverified">Belum diverifikasi</option>
            <option value="under_review">Sedang direview</option>
            <option value="rejected">Ditolak</option>
          </select>
        </div>

        <div className="w-48 space-y-1">
          <label
            htmlFor="fh-precision"
            className="block text-[11px] font-medium text-muted-foreground"
          >
            Presisi Lokasi
          </label>
          <select
            id="fh-precision"
            value={precisionFilter}
            onChange={(e) => setPrecisionFilter(e.target.value)}
            className="h-8 w-full cursor-pointer rounded-md border border-border bg-background px-2 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
          >
            <option value="">Semua presisi</option>
            {LOCATION_PRECISION_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        <div className="ml-auto text-right text-xs text-muted-foreground tabular-nums">
          Menampilkan <strong className="text-foreground">{formatNumberId(items.length)}</strong>{" "}
          dari <strong className="text-foreground">{formatNumberId(total)}</strong> kejadian
        </div>
      </div>

      {isLoading ? (
        <DataStateBoundary
          state="loading"
          title="Memuat histori kejadian banjir"
          description="Mengambil catatan kejadian banjir Kabupaten Karawang dari basis data."
        />
      ) : isError ? (
        <DataStateBoundary
          state="error"
          title="Gagal memuat kejadian banjir"
          description="Terjadi gangguan saat mengambil daftar kejadian banjir."
          onRetry={() => void refetch()}
        />
      ) : items.length === 0 ? (
        <DataStateBoundary
          state="empty"
          title="Tidak ada kejadian yang cocok"
          description="Ubah filter pencarian atau tambahkan laporan kejadian banjir baru."
        />
      ) : (
        <div className="overflow-x-auto rounded-lg border border-border/80 bg-background">
          <table className="w-full min-w-[760px] border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-border bg-surface/70 text-[11px] font-medium text-muted-foreground">
                <th className="px-3.5 py-2.5">Kejadian &amp; Wilayah</th>
                <th className="px-3 py-2.5">Waktu</th>
                <th className="px-3 py-2.5">Presisi &amp; Kedalaman</th>
                <th className="px-3 py-2.5">Sumber &amp; Hotspot</th>
                <th className="px-3 py-2.5">Status</th>
                <th className="px-3.5 py-2.5 text-right">Aksi</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/70">
              {items.map((item) => {
                const statusMeta = getEventStatusMeta(item.verification_status);
                const mapHref = buildMapLink(item.centroid, item.id);
                const isConfirmingDelete = deletingId === item.id;

                return (
                  <tr key={item.id} className="hover:bg-surface/40">
                    <td className="max-w-xs px-3.5 py-2.5 align-top">
                      <div className="font-medium text-foreground">{item.title}</div>
                      {item.area_names.length > 0 && (
                        <div className="mt-0.5 text-[11px] text-muted-foreground">
                          {item.area_names.slice(0, 3).join(", ")}
                        </div>
                      )}
                      {item.verification_note && (
                        <div className="mt-0.5 text-[10.5px] text-muted-foreground">
                          Catatan: {item.verification_note}
                        </div>
                      )}
                    </td>

                    <td className="whitespace-nowrap px-3 py-2.5 align-top text-foreground tabular-nums">
                      {formatEventDateByPrecision(item.event_start, item.time_precision)}
                    </td>

                    <td className="whitespace-nowrap px-3 py-2.5 align-top">
                      <span className="rounded border border-border/80 bg-surface px-1.5 py-0.5 font-mono text-[10.5px] text-foreground">
                        {item.location_precision}
                      </span>
                      {item.reported_depth_cm !== null && (
                        <div className="mt-1 text-[11px] text-muted-foreground tabular-nums">
                          Tinggi: {item.reported_depth_cm} cm
                        </div>
                      )}
                    </td>

                    <td className="max-w-[200px] px-3 py-2.5 align-top">
                      <div className="truncate font-mono text-[10.5px] text-foreground" title={item.source_reference}>
                        {item.source_reference}
                      </div>
                      <div className="mt-0.5 text-[11px] text-muted-foreground tabular-nums">
                        {item.linked_hotspot_count} titik rawan tertaut
                      </div>
                    </td>

                    <td className="whitespace-nowrap px-3 py-2.5 align-top">
                      <span
                        className={`inline-block rounded-md px-2 py-0.5 text-[10.5px] font-medium ${statusMeta.badgeClass}`}
                      >
                        {statusMeta.label}
                      </span>
                    </td>

                    <td className="whitespace-nowrap px-3.5 py-2.5 text-right align-top">
                      {isConfirmingDelete ? (
                        <div className="inline-flex items-center gap-1.5">
                          <Button
                            type="button"
                            size="sm"
                            variant="destructive"
                            className="h-7 px-2 text-[11px]"
                            disabled={deleteMutation.isPending}
                            onClick={() => void handleDelete(item)}
                          >
                            Hapus
                          </Button>
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            className="h-7 px-2 text-[11px]"
                            onClick={() => setDeletingId(null)}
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
                              title="Lihat lokasi kejadian di peta"
                            >
                              <Link href={mapHref}>
                                <MapPin className="h-3.5 w-3.5" aria-hidden="true" />
                                <span>Peta</span>
                              </Link>
                            </Button>
                          )}

                          {canManageEvents && (
                            <>
                              {item.verification_status !== "verified" ? (
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="outline"
                                  className="h-7 gap-1 px-2 text-[11px]"
                                  disabled={verifyMutation.isPending}
                                  onClick={() => void handleQuickVerify(item, "verified")}
                                  title="Tandai terverifikasi"
                                >
                                  <CheckCircle2 className="h-3.5 w-3.5 text-success" aria-hidden="true" />
                                  <span>Verifikasi</span>
                                </Button>
                              ) : (
                                <Button
                                  type="button"
                                  size="icon"
                                  variant="ghost"
                                  className="h-7 w-7 text-muted-foreground"
                                  disabled={verifyMutation.isPending}
                                  onClick={() => void handleQuickVerify(item, "unverified")}
                                  aria-label="Batalkan verifikasi kejadian"
                                  title="Kembalikan ke belum diverifikasi"
                                >
                                  <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                                </Button>
                              )}

                              <Button
                                type="button"
                                size="icon"
                                variant="ghost"
                                className="h-7 w-7 text-muted-foreground hover:text-foreground"
                                onClick={() => setModalEvent({ open: true, item })}
                                aria-label={`Edit ${item.title}`}
                                title="Edit kejadian"
                              >
                                <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                              </Button>

                              <Button
                                type="button"
                                size="icon"
                                variant="ghost"
                                className="h-7 w-7 text-muted-foreground hover:bg-destructive/10 hover:text-destructive"
                                onClick={() => setDeletingId(item.id)}
                                aria-label={`Hapus ${item.title}`}
                                title="Hapus kejadian"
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
      )}

      {modalEvent.open && (
        <EventFormModal
          initial={modalEvent.item}
          onClose={() => setModalEvent({ open: false, item: null })}
          onSaved={(msg) => setBanner({ kind: "ok", text: msg })}
        />
      )}
    </div>
  );
}
