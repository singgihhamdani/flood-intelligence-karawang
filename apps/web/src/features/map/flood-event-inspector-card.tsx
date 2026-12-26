"use client";

import Link from "next/link";
import { useState } from "react";
import {
  CheckCircle2,
  Loader2,
  MapPin,
  Pencil,
  RotateCcw,
  Trash2,
  X,
  XCircle,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import { ApiProblemError } from "@/lib/api/client";
import {
  useCreateFloodEvent,
  useCurrentUser,
  useDeleteFloodEvent,
  useUpdateFloodEvent,
  useVerifyFloodEvent,
} from "@/lib/api/queries";
import type { FloodEventItem } from "@/lib/api/types";
import { formatEventDateByPrecision, formatWibDateTime } from "@/lib/format";
import { useMapStore, type InspectedFeature } from "@/stores/map-store";

export const FLOOD_EVENTS_LAYER_SLUG = "karawang-flood-events";

export const EVENT_SOURCE_OPTIONS = [
  { value: "bpbd", label: "BPBD" },
  { value: "bnpb", label: "BNPB" },
  { value: "pemda", label: "Pemda / OPD" },
  { value: "field_survey", label: "Survei Lapangan" },
  { value: "news_media", label: "Berita / Media" },
  { value: "community", label: "Laporan Warga" },
  { value: "other", label: "Lainnya" },
] as const;

export const LOCATION_PRECISION_OPTIONS = [
  { value: "exact", label: "Koordinat GPS (exact)" },
  { value: "street", label: "Ruas Jalan / RT (street)" },
  { value: "approximate", label: "Perkiraan Titik (approximate)" },
  { value: "village", label: "Tingkat Desa (village)" },
  { value: "district", label: "Tingkat Kecamatan (district)" },
] as const;

const DEFAULT_EVENT_STATUS_META = {
  label: "Belum diverifikasi",
  badgeClass: "bg-muted text-muted-foreground",
};

export const EVENT_STATUS_META: Record<
  string,
  { label: string; badgeClass: string }
> = {
  verified: { label: "Terverifikasi", badgeClass: "bg-success/10 text-success" },
  under_review: { label: "Sedang direview", badgeClass: "bg-primary/10 text-primary" },
  rejected: { label: "Ditolak", badgeClass: "bg-destructive/10 text-destructive" },
  unverified: DEFAULT_EVENT_STATUS_META,
};

export function getEventStatusMeta(status: string): { label: string; badgeClass: string } {
  return EVENT_STATUS_META[status] ?? DEFAULT_EVENT_STATUS_META;
}

function floodEventToInspectedFeature(
  item: FloodEventItem,
  layerName: string,
): InspectedFeature {
  return {
    layerSlug: FLOOD_EVENTS_LAYER_SLUG,
    layerName,
    lngLat: item.centroid ?? undefined,
    properties: {
      id: item.id,
      title: item.title,
      event_start: item.event_start,
      time_precision: item.time_precision,
      location_precision: item.location_precision,
      location_description: item.location_description,
      description: item.description,
      source_type: item.source_type,
      source_reference: item.source_reference,
      reported_depth_cm: item.reported_depth_cm,
      verification_status: item.verification_status,
      verified_by_name: item.verified_by_name,
      verified_at: item.verified_at,
      verification_note: item.verification_note,
      lon: item.centroid?.[0] ?? null,
      lat: item.centroid?.[1] ?? null,
      linked_hotspot_count: item.linked_hotspot_count,
      areas: item.area_names.slice(0, 4).join(", "),
    },
  };
}

function getErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiProblemError) {
    return err.problem.detail || err.message;
  }
  if (err instanceof Error && err.message) {
    return err.message;
  }
  return fallback;
}

function isoToDateInput(iso: string | null | undefined): string {
  if (!iso) {
    return new Date().toISOString().slice(0, 10);
  }
  return iso.slice(0, 10);
}

interface FloodEventInspectorCardProps {
  feature: InspectedFeature;
}

export function FloodEventInspectorCard({ feature }: FloodEventInspectorCardProps) {
  const { data: user } = useCurrentUser();
  const verifyMutation = useVerifyFloodEvent();
  const updateMutation = useUpdateFloodEvent();
  const deleteMutation = useDeleteFloodEvent();

  const mapInteractionMode = useMapStore((s) => s.mapInteractionMode);
  const setInspectedFeature = useMapStore((s) => s.setInspectedFeature);
  const bumpLayerRevision = useMapStore((s) => s.bumpLayerRevision);
  const startMoveFloodEvent = useMapStore((s) => s.startMoveFloodEvent);
  const cancelMapInteraction = useMapStore((s) => s.cancelMapInteraction);

  const eventId = typeof feature.properties.id === "string" ? feature.properties.id : null;
  const title = String(feature.properties.title ?? "Kejadian Banjir");
  const eventStart =
    typeof feature.properties.event_start === "string" ? feature.properties.event_start : null;
  const timePrecision =
    typeof feature.properties.time_precision === "string"
      ? feature.properties.time_precision
      : "date";
  const locationPrecision =
    typeof feature.properties.location_precision === "string"
      ? feature.properties.location_precision
      : "exact";
  const sourceType =
    typeof feature.properties.source_type === "string"
      ? feature.properties.source_type
      : "field_survey";
  const sourceRef =
    typeof feature.properties.source_reference === "string"
      ? feature.properties.source_reference
      : "";
  const depthCm =
    typeof feature.properties.reported_depth_cm === "number"
      ? feature.properties.reported_depth_cm
      : null;
  const status = String(feature.properties.verification_status ?? "unverified");
  const statusMeta = getEventStatusMeta(status);
  const areas =
    typeof feature.properties.areas === "string" && feature.properties.areas.trim()
      ? feature.properties.areas
      : null;
  const linkedHotspots = Number(feature.properties.linked_hotspot_count ?? 0);
  const verifiedBy =
    typeof feature.properties.verified_by_name === "string"
      ? feature.properties.verified_by_name
      : null;
  const verifiedAt =
    typeof feature.properties.verified_at === "string" ? feature.properties.verified_at : null;
  const existingNote =
    typeof feature.properties.verification_note === "string"
      ? feature.properties.verification_note
      : "";

  const initialLon =
    typeof feature.properties.lon === "number"
      ? feature.properties.lon
      : (feature.lngLat?.[0] ?? null);
  const initialLat =
    typeof feature.properties.lat === "number"
      ? feature.properties.lat
      : (feature.lngLat?.[1] ?? null);

  const canManageEvents = Boolean(user?.permissions.includes("manage_events"));

  const [mode, setMode] = useState<"view" | "edit" | "delete">("view");
  const [editTitle, setEditTitle] = useState(title);
  const [editDate, setEditDate] = useState(isoToDateInput(eventStart));
  const [editPrecision, setEditPrecision] = useState(locationPrecision);
  const [editDepth, setEditDepth] = useState(depthCm !== null ? String(depthCm) : "");
  const [editSourceType, setEditSourceType] = useState(sourceType);
  const [editSourceRef, setEditSourceRef] = useState(sourceRef);
  const [editStatus, setEditStatus] = useState(status);
  const [editNote, setEditNote] = useState(existingNote);
  const [deleteReason, setDeleteReason] = useState("");
  const [feedback, setFeedback] = useState<{ kind: "ok" | "error"; text: string } | null>(null);

  const isMovingThisEvent =
    eventId !== null &&
    mapInteractionMode.kind === "move_flood_event" &&
    mapInteractionMode.eventId === eventId;

  const activeLngLat: [number, number] | null = isMovingThisEvent
    ? mapInteractionMode.pickedLngLat
    : initialLon !== null && initialLat !== null
      ? [initialLon, initialLat]
      : null;

  const isBusy =
    verifyMutation.isPending || updateMutation.isPending || deleteMutation.isPending;

  const refreshLayers = () => {
    bumpLayerRevision(FLOOD_EVENTS_LAYER_SLUG);
    bumpLayerRevision("karawang-inundation-hotspots");
  };

  const handleQuickVerify = async (
    nextStatus: "verified" | "unverified" | "rejected" | "under_review",
  ) => {
    if (!eventId) {
      return;
    }
    setFeedback(null);
    try {
      const updated = await verifyMutation.mutateAsync({
        id: eventId,
        payload: {
          verification_status: nextStatus,
          verification_note: existingNote || null,
        },
      });
      refreshLayers();
      setInspectedFeature(floodEventToInspectedFeature(updated, feature.layerName));
      setFeedback({
        kind: "ok",
        text: `Status kejadian diperbarui menjadi ${EVENT_STATUS_META[nextStatus]?.label ?? nextStatus}.`,
      });
    } catch (err) {
      setFeedback({
        kind: "error",
        text: getErrorMessage(err, "Gagal memperbarui status verifikasi kejadian."),
      });
    }
  };

  const handleEnterEdit = () => {
    setEditTitle(title);
    setEditDate(isoToDateInput(eventStart));
    setEditPrecision(locationPrecision);
    setEditDepth(depthCm !== null ? String(depthCm) : "");
    setEditSourceType(sourceType);
    setEditSourceRef(sourceRef);
    setEditStatus(status);
    setEditNote(existingNote);
    setFeedback(null);
    setMode("edit");
  };

  const handleCancelEdit = () => {
    if (isMovingThisEvent) {
      cancelMapInteraction();
    }
    setFeedback(null);
    setMode("view");
  };

  const handleToggleMovePin = () => {
    if (!eventId) {
      return;
    }
    if (isMovingThisEvent) {
      cancelMapInteraction();
      return;
    }
    if (activeLngLat) {
      startMoveFloodEvent(eventId, activeLngLat);
    }
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!eventId) {
      return;
    }
    const trimmedTitle = editTitle.trim();
    if (trimmedTitle.length < 3) {
      setFeedback({ kind: "error", text: "Judul kejadian minimal 3 karakter." });
      return;
    }
    const parsedDepth = editDepth.trim() ? Number(editDepth) : undefined;
    if (parsedDepth !== undefined && (!Number.isFinite(parsedDepth) || parsedDepth < 0)) {
      setFeedback({ kind: "error", text: "Kedalaman harus berupa angka positif (cm)." });
      return;
    }

    setFeedback(null);
    try {
      const updated = await updateMutation.mutateAsync({
        id: eventId,
        payload: {
          title: trimmedTitle,
          event_start: `${editDate}T00:00:00+07:00`,
          location_precision: editPrecision as
            | "exact"
            | "approximate"
            | "street"
            | "village"
            | "district"
            | "regency",
          source_type: editSourceType as
            | "bpbd"
            | "bnpb"
            | "pemda"
            | "field_survey"
            | "news_media"
            | "community"
            | "other",
          source_reference: editSourceRef.trim() || "Input manual",
          reported_depth_cm: parsedDepth,
          verification_status: editStatus as
            | "unverified"
            | "under_review"
            | "verified"
            | "rejected",
          verification_note: editNote.trim(),
          ...(isMovingThisEvent
            ? {
                lon: mapInteractionMode.pickedLngLat[0],
                lat: mapInteractionMode.pickedLngLat[1],
              }
            : {}),
        },
      });
      if (isMovingThisEvent) {
        cancelMapInteraction();
      }
      refreshLayers();
      setInspectedFeature(floodEventToInspectedFeature(updated, feature.layerName));
      setMode("view");
      setFeedback({ kind: "ok", text: "Perubahan kejadian banjir tersimpan." });
    } catch (err) {
      setFeedback({
        kind: "error",
        text: getErrorMessage(err, "Gagal menyimpan perubahan kejadian banjir."),
      });
    }
  };

  const handleConfirmDelete = async () => {
    if (!eventId) {
      return;
    }
    setFeedback(null);
    try {
      await deleteMutation.mutateAsync({
        id: eventId,
        reason: deleteReason.trim() || undefined,
      });
      if (isMovingThisEvent) {
        cancelMapInteraction();
      }
      refreshLayers();
      setInspectedFeature(null);
    } catch (err) {
      setFeedback({
        kind: "error",
        text: getErrorMessage(err, "Gagal menghapus kejadian banjir."),
      });
    }
  };

  if (mode === "edit") {
    return (
      <form
        onSubmit={(e) => void handleSaveEdit(e)}
        className="space-y-3 rounded-lg border border-primary/35 bg-surface/60 p-3 text-xs"
      >
        <div className="flex items-center justify-between gap-2">
          <span className="font-semibold text-foreground">Edit Kejadian Banjir</span>
          <button
            type="button"
            onClick={handleCancelEdit}
            aria-label="Batal edit kejadian"
            className="cursor-pointer rounded p-0.5 text-muted-foreground hover:bg-background hover:text-foreground"
          >
            <X className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        </div>

        <div className="space-y-1">
          <label htmlFor="edit-ev-title" className="block text-[11px] font-medium text-foreground">
            Judul Kejadian
          </label>
          <input
            id="edit-ev-title"
            type="text"
            required
            minLength={3}
            maxLength={240}
            value={editTitle}
            onChange={(e) => setEditTitle(e.target.value)}
            className="h-8 w-full rounded-md border border-border bg-background px-2.5 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
          />
        </div>

        <div className="grid grid-cols-2 gap-2">
          <div className="space-y-1">
            <label htmlFor="edit-ev-date" className="block text-[11px] font-medium text-foreground">
              Tanggal
            </label>
            <input
              id="edit-ev-date"
              type="date"
              required
              value={editDate}
              onChange={(e) => setEditDate(e.target.value)}
              className="h-8 w-full rounded-md border border-border bg-background px-2 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
            />
          </div>
          <div className="space-y-1">
            <label htmlFor="edit-ev-depth" className="block text-[11px] font-medium text-foreground">
              Kedalaman (cm)
            </label>
            <input
              id="edit-ev-depth"
              type="number"
              min={0}
              max={1000}
              step="any"
              value={editDepth}
              onChange={(e) => setEditDepth(e.target.value)}
              placeholder="Opsional"
              className="h-8 w-full rounded-md border border-border bg-background px-2 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
            />
          </div>
        </div>

        <div className="space-y-1">
          <label htmlFor="edit-ev-precision" className="block text-[11px] font-medium text-foreground">
            Presisi Lokasi
          </label>
          <select
            id="edit-ev-precision"
            value={editPrecision}
            onChange={(e) => setEditPrecision(e.target.value)}
            className="h-8 w-full cursor-pointer rounded-md border border-border bg-background px-2 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
          >
            {LOCATION_PRECISION_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        <div className="grid grid-cols-2 gap-2">
          <div className="space-y-1">
            <label htmlFor="edit-ev-source" className="block text-[11px] font-medium text-foreground">
              Sumber
            </label>
            <select
              id="edit-ev-source"
              value={editSourceType}
              onChange={(e) => setEditSourceType(e.target.value)}
              className="h-8 w-full cursor-pointer rounded-md border border-border bg-background px-2 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
            >
              {EVENT_SOURCE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-1">
            <label htmlFor="edit-ev-status" className="block text-[11px] font-medium text-foreground">
              Verifikasi
            </label>
            <select
              id="edit-ev-status"
              value={editStatus}
              onChange={(e) => setEditStatus(e.target.value)}
              className="h-8 w-full cursor-pointer rounded-md border border-border bg-background px-2 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
            >
              <option value="verified">Terverifikasi</option>
              <option value="under_review">Sedang direview</option>
              <option value="unverified">Belum diverifikasi</option>
              <option value="rejected">Ditolak</option>
            </select>
          </div>
        </div>

        <div className="space-y-1">
          <label htmlFor="edit-ev-ref" className="block text-[11px] font-medium text-foreground">
            Rujukan Sumber
          </label>
          <input
            id="edit-ev-ref"
            type="text"
            required
            minLength={2}
            maxLength={300}
            value={editSourceRef}
            onChange={(e) => setEditSourceRef(e.target.value)}
            className="h-8 w-full rounded-md border border-border bg-background px-2.5 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
          />
        </div>

        <div className="space-y-1.5 border-t border-border/60 pt-2">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-medium text-foreground">Koordinat Titik</span>
            <Button
              type="button"
              size="sm"
              variant={isMovingThisEvent ? "default" : "outline"}
              className="h-6 gap-1 px-2 text-[11px]"
              onClick={handleToggleMovePin}
            >
              <MapPin className="h-3 w-3" aria-hidden="true" />
              <span>{isMovingThisEvent ? "Selesai geser" : "Geser di peta"}</span>
            </Button>
          </div>
          {activeLngLat && (
            <p className="font-mono text-[10.5px] text-muted-foreground tabular-nums">
              {activeLngLat[1].toFixed(5)}°, {activeLngLat[0].toFixed(5)}°
            </p>
          )}
        </div>

        <div className="space-y-1">
          <label htmlFor="edit-ev-note" className="block text-[11px] font-medium text-foreground">
            Catatan Verifikasi (opsional)
          </label>
          <textarea
            id="edit-ev-note"
            rows={2}
            maxLength={500}
            value={editNote}
            onChange={(e) => setEditNote(e.target.value)}
            className="w-full rounded-md border border-border bg-background px-2.5 py-1.5 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
          />
        </div>

        {feedback && (
          <p
            role="alert"
            className={`rounded-md px-2.5 py-1.5 text-[11px] ${
              feedback.kind === "error"
                ? "bg-destructive/10 text-destructive"
                : "bg-success/10 text-success"
            }`}
          >
            {feedback.text}
          </p>
        )}

        <div className="flex items-center gap-2 pt-1">
          <Button type="submit" size="sm" className="h-8 flex-1 text-xs" disabled={isBusy}>
            {updateMutation.isPending && (
              <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" aria-hidden="true" />
            )}
            Simpan Perubahan
          </Button>
          <Button
            type="button"
            size="sm"
            variant="outline"
            className="h-8 px-3 text-xs"
            onClick={handleCancelEdit}
            disabled={isBusy}
          >
            Batal
          </Button>
        </div>
      </form>
    );
  }

  return (
    <div className="space-y-3 rounded-lg border border-border/80 bg-surface/60 p-3 text-[11px]">
      <div className="space-y-1.5">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className={`rounded-md px-2 py-0.5 text-[10.5px] font-medium ${statusMeta.badgeClass}`}>
            {statusMeta.label}
          </span>
          <span className="rounded-md border border-border/80 bg-background px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground">
            {locationPrecision}
          </span>
        </div>
        <div className="text-sm font-semibold leading-snug text-foreground">{title}</div>
      </div>

      <dl className="space-y-1.5 border-t border-border/60 pt-2">
        <div className="flex justify-between gap-3">
          <dt className="text-muted-foreground">Waktu Kejadian</dt>
          <dd className="text-right font-medium text-foreground">
            {formatEventDateByPrecision(eventStart, timePrecision)}
          </dd>
        </div>
        {areas && (
          <div className="flex justify-between gap-3">
            <dt className="text-muted-foreground">Wilayah</dt>
            <dd className="text-right font-medium text-foreground">{areas}</dd>
          </div>
        )}
        {depthCm !== null && (
          <div className="flex justify-between gap-3">
            <dt className="text-muted-foreground">Kedalaman Dilaporkan</dt>
            <dd className="text-right font-medium text-foreground tabular-nums">{depthCm} cm</dd>
          </div>
        )}
        <div className="flex justify-between gap-3">
          <dt className="text-muted-foreground">Tautan Titik Rawan</dt>
          <dd className="text-right font-medium text-foreground tabular-nums">
            {linkedHotspots} titik
          </dd>
        </div>
        <div className="flex justify-between gap-3">
          <dt className="text-muted-foreground">Rujukan</dt>
          <dd className="text-right font-mono text-[10.5px] text-foreground">
            {sourceRef || "-"}
          </dd>
        </div>
        {verifiedBy && (
          <div className="flex justify-between gap-3">
            <dt className="text-muted-foreground">Diverifikasi oleh</dt>
            <dd className="text-right text-foreground">{verifiedBy}</dd>
          </div>
        )}
        {verifiedAt && (
          <div className="flex justify-between gap-3">
            <dt className="text-muted-foreground">Waktu verifikasi</dt>
            <dd className="text-right text-foreground tabular-nums">
              {formatWibDateTime(verifiedAt)}
            </dd>
          </div>
        )}
        {existingNote && (
          <div className="space-y-0.5 pt-1">
            <dt className="text-muted-foreground">Catatan</dt>
            <dd className="leading-snug text-foreground">{existingNote}</dd>
          </div>
        )}
      </dl>

      {feedback && (
        <p
          role="status"
          aria-live="polite"
          className={`rounded-md px-2.5 py-1.5 text-[11px] ${
            feedback.kind === "error"
              ? "bg-destructive/10 text-destructive"
              : "bg-success/10 text-success"
          }`}
        >
          {feedback.text}
        </p>
      )}

      {eventId && (
        <div className="space-y-2 border-t border-border/60 pt-2.5">
          {!user ? (
            <p className="leading-snug text-muted-foreground">
              <Link
                href="/login"
                className="font-medium text-primary underline-offset-2 hover:underline"
              >
                Masuk sebagai Operator, Analis, atau Admin
              </Link>{" "}
              untuk memverifikasi atau mengedit kejadian ini.
            </p>
          ) : !canManageEvents ? (
            <p className="leading-snug text-muted-foreground">
              Akun Anda hanya memiliki akses baca untuk kejadian banjir.
            </p>
          ) : mode === "delete" ? (
            <div className="space-y-2 rounded-md border border-destructive/30 bg-destructive/5 p-2.5">
              <p className="font-medium text-foreground">
                Hapus kejadian ini? Tautan bukti hotspot terkait akan dihitung ulang otomatis.
              </p>
              <div className="space-y-1">
                <label
                  htmlFor="delete-event-reason"
                  className="block text-[10.5px] text-muted-foreground"
                >
                  Alasan penghapusan (opsional)
                </label>
                <input
                  id="delete-event-reason"
                  type="text"
                  maxLength={500}
                  value={deleteReason}
                  onChange={(e) => setDeleteReason(e.target.value)}
                  placeholder="Contoh: Laporan ganda atau data uji coba"
                  className="h-7 w-full rounded border border-border bg-background px-2 text-[11px] text-foreground outline-none focus:border-primary"
                />
              </div>
              <div className="flex items-center gap-1.5">
                <Button
                  type="button"
                  size="sm"
                  variant="destructive"
                  className="h-7 flex-1 text-[11px]"
                  disabled={isBusy}
                  onClick={() => void handleConfirmDelete()}
                >
                  {deleteMutation.isPending && (
                    <Loader2 className="mr-1 h-3 w-3 animate-spin" aria-hidden="true" />
                  )}
                  Ya, Hapus
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="h-7 px-2.5 text-[11px]"
                  disabled={isBusy}
                  onClick={() => {
                    setMode("view");
                    setDeleteReason("");
                  }}
                >
                  Batal
                </Button>
              </div>
            </div>
          ) : (
            <div className="flex flex-wrap items-center gap-1.5">
              {status !== "verified" ? (
                <Button
                  type="button"
                  size="sm"
                  className="h-7 flex-1 gap-1 text-xs"
                  disabled={isBusy}
                  onClick={() => void handleQuickVerify("verified")}
                >
                  {verifyMutation.isPending ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  ) : (
                    <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  Verifikasi
                </Button>
              ) : (
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="h-7 flex-1 gap-1 text-xs"
                  disabled={isBusy}
                  onClick={() => void handleQuickVerify("unverified")}
                >
                  {verifyMutation.isPending ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  ) : (
                    <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  Batal Verifikasi
                </Button>
              )}

              {status !== "rejected" && (
                <Button
                  type="button"
                  size="icon"
                  variant="ghost"
                  className="h-7 w-7 text-muted-foreground hover:bg-warning/15 hover:text-foreground"
                  disabled={isBusy}
                  aria-label="Tolak laporan kejadian"
                  title="Tandai ditolak"
                  onClick={() => void handleQuickVerify("rejected")}
                >
                  <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                </Button>
              )}

              <Button
                type="button"
                size="sm"
                variant="outline"
                className="h-7 gap-1 px-2 text-xs"
                disabled={isBusy}
                onClick={handleEnterEdit}
              >
                <Pencil className="h-3 w-3" aria-hidden="true" />
                Edit
              </Button>

              <Button
                type="button"
                size="icon"
                variant="ghost"
                className="h-7 w-7 text-muted-foreground hover:bg-destructive/10 hover:text-destructive"
                disabled={isBusy}
                aria-label="Hapus kejadian banjir"
                title="Hapus kejadian banjir"
                onClick={() => {
                  setFeedback(null);
                  setMode("delete");
                }}
              >
                <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
              </Button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

interface FloodEventCreatePanelProps {
  layerName: string;
}

export function FloodEventCreatePanel({ layerName }: FloodEventCreatePanelProps) {
  const createMutation = useCreateFloodEvent();
  const mapInteractionMode = useMapStore((s) => s.mapInteractionMode);
  const setInspectedFeature = useMapStore((s) => s.setInspectedFeature);
  const bumpLayerRevision = useMapStore((s) => s.bumpLayerRevision);
  const cancelMapInteraction = useMapStore((s) => s.cancelMapInteraction);

  const [title, setTitle] = useState("");
  const [date, setDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [depthCm, setDepthCm] = useState("");
  const [sourceType, setSourceType] = useState<
    "bpbd" | "bnpb" | "pemda" | "field_survey" | "news_media" | "community" | "other"
  >("field_survey");
  const [sourceRef, setSourceRef] = useState("Survei lapangan petugas");
  const [status, setStatus] = useState<"unverified" | "under_review" | "verified" | "rejected">(
    "verified",
  );
  const [errorText, setErrorText] = useState<string | null>(null);

  const pickedLngLat =
    mapInteractionMode.kind === "create_flood_event" ? mapInteractionMode.pickedLngLat : null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pickedLngLat) {
      setErrorText("Klik lokasi kejadian banjir pada peta terlebih dahulu.");
      return;
    }
    const trimmedTitle = title.trim();
    if (trimmedTitle.length < 3) {
      setErrorText("Judul kejadian minimal 3 karakter.");
      return;
    }

    setErrorText(null);
    try {
      const result = await createMutation.mutateAsync({
        title: trimmedTitle,
        event_start: `${date}T00:00:00+07:00`,
        time_precision: "date",
        location_precision: "exact",
        lon: pickedLngLat[0],
        lat: pickedLngLat[1],
        source_type: sourceType,
        source_reference: sourceRef.trim() || "Input manual peta",
        reported_depth_cm: depthCm.trim() ? Number(depthCm) : null,
        verification_status: status,
      });
      bumpLayerRevision(FLOOD_EVENTS_LAYER_SLUG);
      bumpLayerRevision("karawang-inundation-hotspots");
      setInspectedFeature(floodEventToInspectedFeature(result.event, layerName));
    } catch (err) {
      setErrorText(getErrorMessage(err, "Gagal menyimpan laporan kejadian banjir."));
    }
  };

  return (
    <form onSubmit={(e) => void handleSubmit(e)} className="space-y-3 text-xs">
      <div className="flex items-start justify-between gap-2">
        <div>
          <p className="text-[10px] font-medium uppercase tracking-wide text-muted-foreground">
            Input Bukti E2
          </p>
          <h3 className="text-sm font-semibold text-foreground">Lapor Kejadian Banjir</h3>
        </div>
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="h-6 w-6"
          onClick={cancelMapInteraction}
          aria-label="Tutup form lapor kejadian banjir"
        >
          <X className="h-3.5 w-3.5" aria-hidden="true" />
        </Button>
      </div>

      <div
        className={`rounded-md border px-2.5 py-2 text-[11px] ${
          pickedLngLat
            ? "border-primary/30 bg-primary/5 text-foreground"
            : "border-warning/40 bg-warning/5 text-foreground"
        }`}
      >
        <div className="flex items-center gap-1.5 font-medium">
          <MapPin className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
          <span>{pickedLngLat ? "Titik kejadian terpilih" : "Pilih lokasi di peta"}</span>
        </div>
        {pickedLngLat ? (
          <p className="mt-1 font-mono text-[10.5px] text-muted-foreground tabular-nums">
            {pickedLngLat[1].toFixed(5)}°, {pickedLngLat[0].toFixed(5)}° (klik ulang atau seret pin
            biru)
          </p>
        ) : (
          <p className="mt-0.5 text-muted-foreground">
            Klik langsung pada peta untuk menentukan titik kejadian banjir.
          </p>
        )}
      </div>

      <div className="space-y-1">
        <label htmlFor="create-ev-title" className="block text-[11px] font-medium text-foreground">
          Judul Kejadian
        </label>
        <input
          id="create-ev-title"
          type="text"
          required
          minLength={3}
          maxLength={240}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="Contoh: Genangan luapan Citarum Karangligar"
          className="h-8 w-full rounded-md border border-border bg-background px-2.5 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
        />
      </div>

      <div className="grid grid-cols-2 gap-2">
        <div className="space-y-1">
          <label htmlFor="create-ev-date" className="block text-[11px] font-medium text-foreground">
            Tanggal
          </label>
          <input
            id="create-ev-date"
            type="date"
            required
            value={date}
            onChange={(e) => setDate(e.target.value)}
            className="h-8 w-full rounded-md border border-border bg-background px-2 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
          />
        </div>
        <div className="space-y-1">
          <label htmlFor="create-ev-depth" className="block text-[11px] font-medium text-foreground">
            Kedalaman (cm)
          </label>
          <input
            id="create-ev-depth"
            type="number"
            min={0}
            max={1000}
            step="any"
            value={depthCm}
            onChange={(e) => setDepthCm(e.target.value)}
            placeholder="Misal: 60"
            className="h-8 w-full rounded-md border border-border bg-background px-2 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
          />
        </div>
      </div>

      <div className="grid grid-cols-2 gap-2">
        <div className="space-y-1">
          <label htmlFor="create-ev-source" className="block text-[11px] font-medium text-foreground">
            Sumber
          </label>
          <select
            id="create-ev-source"
            value={sourceType}
            onChange={(e) => setSourceType(e.target.value as typeof sourceType)}
            className="h-8 w-full cursor-pointer rounded-md border border-border bg-background px-2 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
          >
            {EVENT_SOURCE_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <label htmlFor="create-ev-status" className="block text-[11px] font-medium text-foreground">
            Verifikasi
          </label>
          <select
            id="create-ev-status"
            value={status}
            onChange={(e) => setStatus(e.target.value as typeof status)}
            className="h-8 w-full cursor-pointer rounded-md border border-border bg-background px-2 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
          >
            <option value="verified">Terverifikasi</option>
            <option value="unverified">Belum diverifikasi</option>
            <option value="under_review">Sedang direview</option>
          </select>
        </div>
      </div>

      <div className="space-y-1">
        <label htmlFor="create-ev-ref" className="block text-[11px] font-medium text-foreground">
          Rujukan Sumber
        </label>
        <input
          id="create-ev-ref"
          type="text"
          required
          minLength={2}
          maxLength={300}
          value={sourceRef}
          onChange={(e) => setSourceRef(e.target.value)}
          className="h-8 w-full rounded-md border border-border bg-background px-2.5 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
        />
      </div>

      {errorText && (
        <p role="alert" className="rounded-md bg-destructive/10 px-2.5 py-1.5 text-[11px] text-destructive">
          {errorText}
        </p>
      )}

      <div className="flex items-center gap-2 pt-1">
        <Button
          type="submit"
          size="sm"
          className="h-8 flex-1 text-xs"
          disabled={!pickedLngLat || title.trim().length < 3 || createMutation.isPending}
        >
          {createMutation.isPending && (
            <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" aria-hidden="true" />
          )}
          Simpan Kejadian
        </Button>
        <Button
          type="button"
          size="sm"
          variant="outline"
          className="h-8 px-3 text-xs"
          onClick={cancelMapInteraction}
          disabled={createMutation.isPending}
        >
          Batal
        </Button>
      </div>
    </form>
  );
}
