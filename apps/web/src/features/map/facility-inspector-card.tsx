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
} from "lucide-react";

import { DataOriginBadge } from "@/components/feedback/data-origin-badge";
import { Button } from "@/components/ui/button";
import {
  CRITICAL_FACILITIES_LAYER_SLUG,
  FACILITY_TYPE_DISPLAY,
} from "@/features/map/facility-filters";
import { ApiProblemError } from "@/lib/api/client";
import {
  useCreateFacility,
  useCurrentUser,
  useDeactivateFacility,
  useUpdateFacility,
  useVerifyFacility,
} from "@/lib/api/queries";
import type {
  FacilityItem,
  FacilityTypeCode,
  FacilityVerificationStatus,
} from "@/lib/api/types";
import { formatWibDateTime } from "@/lib/format";
import { useMapStore, type InspectedFeature } from "@/stores/map-store";

const FACILITY_TYPE_OPTIONS: Array<{ value: FacilityTypeCode; label: string }> = Object.entries(
  FACILITY_TYPE_DISPLAY,
).map(([value, meta]) => ({
  value: value as FacilityTypeCode,
  label: meta.label,
}));

function facilityItemToInspectedFeature(
  item: FacilityItem,
  layerName: string,
): InspectedFeature {
  const typeMeta = FACILITY_TYPE_DISPLAY[item.facility_type];
  return {
    layerSlug: CRITICAL_FACILITIES_LAYER_SLUG,
    layerName,
    lngLat:
      item.lon !== null && item.lat !== null ? [item.lon, item.lat] : undefined,
    properties: {
      id: item.id,
      name: item.name ?? `Fasilitas (${typeMeta?.label ?? item.facility_type})`,
      facility_type: item.facility_type,
      verification_status: item.verification_status,
      admin_area_id: item.admin_area_id,
      admin_area_name: item.admin_area_name,
      in_admin_region: item.in_admin_region,
      source_feature_id: item.source_feature_id,
      lon: item.lon,
      lat: item.lat,
      verification_note: item.verification_note,
      verified_by: item.verified_by,
      verified_at: item.verified_at,
      manual_override: item.manual_override,
      updated_at: item.updated_at,
      data_origin: "reported",
      prototype_source: item.verification_status !== "verified",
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

interface FacilityInspectorCardProps {
  feature: InspectedFeature;
}

export function FacilityInspectorCard({ feature }: FacilityInspectorCardProps) {
  const { data: user } = useCurrentUser();
  const verifyMutation = useVerifyFacility();
  const updateMutation = useUpdateFacility();
  const deactivateMutation = useDeactivateFacility();

  const mapInteractionMode = useMapStore((s) => s.mapInteractionMode);
  const setInspectedFeature = useMapStore((s) => s.setInspectedFeature);
  const bumpLayerRevision = useMapStore((s) => s.bumpLayerRevision);
  const startMoveFacility = useMapStore((s) => s.startMoveFacility);
  const cancelMapInteraction = useMapStore((s) => s.cancelMapInteraction);

  const facilityId =
    typeof feature.properties.id === "string" ? feature.properties.id : null;
  const rawType = String(feature.properties.facility_type ?? "other") as FacilityTypeCode;
  const typeMeta = FACILITY_TYPE_DISPLAY[rawType] ?? {
    label: rawType,
    color: "#64748B",
  };
  const rawName = String(feature.properties.name ?? "").trim();
  const isGenericFallback = /^Fasilitas\s*\([^)]+\)$/i.test(rawName) || !rawName;
  const displayName = isGenericFallback ? `${typeMeta.label} (tanpa nama)` : rawName;
  const villageName =
    typeof feature.properties.admin_area_name === "string" &&
    feature.properties.admin_area_name.trim()
      ? feature.properties.admin_area_name
      : null;
  const inRegion = Boolean(feature.properties.in_admin_region);
  const verified = feature.properties.verification_status === "verified";
  const osmRef =
    typeof feature.properties.source_feature_id === "string"
      ? feature.properties.source_feature_id
      : null;
  const existingNote =
    typeof feature.properties.verification_note === "string"
      ? feature.properties.verification_note
      : "";
  const verifiedBy =
    typeof feature.properties.verified_by === "string"
      ? feature.properties.verified_by
      : null;
  const verifiedAt =
    typeof feature.properties.verified_at === "string"
      ? feature.properties.verified_at
      : null;
  const manualOverride = Boolean(feature.properties.manual_override);

  const initialLon =
    typeof feature.properties.lon === "number"
      ? feature.properties.lon
      : (feature.lngLat?.[0] ?? null);
  const initialLat =
    typeof feature.properties.lat === "number"
      ? feature.properties.lat
      : (feature.lngLat?.[1] ?? null);

  const canManageData = Boolean(user?.permissions.includes("manage_data"));

  const [mode, setMode] = useState<"view" | "edit" | "delete">("view");
  const [editName, setEditName] = useState(isGenericFallback ? "" : rawName);
  const [editType, setEditType] = useState<FacilityTypeCode>(
    rawType in FACILITY_TYPE_DISPLAY ? rawType : "other",
  );
  const [editStatus, setEditStatus] = useState<FacilityVerificationStatus>(
    verified ? "verified" : "unverified",
  );
  const [editNote, setEditNote] = useState(existingNote);
  const [deleteReason, setDeleteReason] = useState("");
  const [feedback, setFeedback] = useState<{ kind: "ok" | "error"; text: string } | null>(
    null,
  );

  const isMovingThisFacility =
    facilityId !== null &&
    mapInteractionMode.kind === "move_facility" &&
    mapInteractionMode.facilityId === facilityId;

  const activeLngLat: [number, number] | null = isMovingThisFacility
    ? mapInteractionMode.pickedLngLat
    : initialLon !== null && initialLat !== null
      ? [initialLon, initialLat]
      : null;

  const isBusy =
    verifyMutation.isPending ||
    updateMutation.isPending ||
    deactivateMutation.isPending;

  const handleQuickVerify = async (nextStatus: FacilityVerificationStatus) => {
    if (!facilityId) {
      return;
    }
    setFeedback(null);
    try {
      const updated = await verifyMutation.mutateAsync({
        id: facilityId,
        payload: {
          verification_status: nextStatus,
          verification_note: existingNote || null,
        },
      });
      bumpLayerRevision(CRITICAL_FACILITIES_LAYER_SLUG);
      setInspectedFeature(facilityItemToInspectedFeature(updated, feature.layerName));
      setFeedback({
        kind: "ok",
        text:
          nextStatus === "verified"
            ? "Fasilitas berhasil ditandai terverifikasi."
            : "Status verifikasi dikembalikan ke belum diverifikasi.",
      });
    } catch (err) {
      setFeedback({
        kind: "error",
        text: getErrorMessage(err, "Gagal memperbarui status verifikasi."),
      });
    }
  };

  const handleEnterEdit = () => {
    setEditName(isGenericFallback ? "" : rawName);
    setEditType(rawType in FACILITY_TYPE_DISPLAY ? rawType : "other");
    setEditStatus(verified ? "verified" : "unverified");
    setEditNote(existingNote);
    setFeedback(null);
    setMode("edit");
  };

  const handleCancelEdit = () => {
    if (isMovingThisFacility) {
      cancelMapInteraction();
    }
    setFeedback(null);
    setMode("view");
  };

  const handleToggleMovePin = () => {
    if (!facilityId) {
      return;
    }
    if (isMovingThisFacility) {
      cancelMapInteraction();
      return;
    }
    if (activeLngLat) {
      startMoveFacility(facilityId, activeLngLat);
    }
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!facilityId) {
      return;
    }
    const trimmedName = editName.trim();
    if (trimmedName.length < 2) {
      setFeedback({ kind: "error", text: "Nama fasilitas minimal 2 karakter." });
      return;
    }

    setFeedback(null);
    try {
      const updated = await updateMutation.mutateAsync({
        id: facilityId,
        payload: {
          name: trimmedName,
          facility_type: editType,
          verification_status: editStatus,
          verification_note: editNote.trim() || "",
          ...(isMovingThisFacility
            ? {
                lon: mapInteractionMode.pickedLngLat[0],
                lat: mapInteractionMode.pickedLngLat[1],
              }
            : {}),
        },
      });
      if (isMovingThisFacility) {
        cancelMapInteraction();
      }
      bumpLayerRevision(CRITICAL_FACILITIES_LAYER_SLUG);
      setInspectedFeature(facilityItemToInspectedFeature(updated, feature.layerName));
      setMode("view");
      setFeedback({ kind: "ok", text: "Perubahan fasilitas tersimpan." });
    } catch (err) {
      setFeedback({
        kind: "error",
        text: getErrorMessage(err, "Gagal menyimpan perubahan fasilitas."),
      });
    }
  };

  const handleConfirmDeactivate = async () => {
    if (!facilityId) {
      return;
    }
    setFeedback(null);
    try {
      await deactivateMutation.mutateAsync({
        id: facilityId,
        reason: deleteReason.trim() || undefined,
      });
      if (isMovingThisFacility) {
        cancelMapInteraction();
      }
      bumpLayerRevision(CRITICAL_FACILITIES_LAYER_SLUG);
      setInspectedFeature(null);
    } catch (err) {
      setFeedback({
        kind: "error",
        text: getErrorMessage(err, "Gagal menonaktifkan fasilitas."),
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
          <span className="font-semibold text-foreground">Edit Fasilitas</span>
          <button
            type="button"
            onClick={handleCancelEdit}
            aria-label="Batal edit fasilitas"
            className="cursor-pointer rounded p-0.5 text-muted-foreground hover:bg-background hover:text-foreground focus-visible:outline-2 focus-visible:outline-primary"
          >
            <X className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        </div>

        <div className="space-y-1">
          <label htmlFor="edit-facility-name" className="block text-[11px] font-medium text-foreground">
            Nama Fasilitas
          </label>
          <input
            id="edit-facility-name"
            type="text"
            required
            minLength={2}
            maxLength={200}
            value={editName}
            onChange={(e) => setEditName(e.target.value)}
            placeholder="Contoh: Puskesmas Kondangjaya"
            className="h-8 w-full rounded-md border border-border bg-background px-2.5 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
          />
        </div>

        <div className="space-y-1">
          <label htmlFor="edit-facility-type" className="block text-[11px] font-medium text-foreground">
            Jenis Fasilitas
          </label>
          <select
            id="edit-facility-type"
            value={editType}
            onChange={(e) => setEditType(e.target.value as FacilityTypeCode)}
            className="h-8 w-full cursor-pointer rounded-md border border-border bg-background px-2 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
          >
            {FACILITY_TYPE_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        <div className="space-y-1">
          <label htmlFor="edit-facility-status" className="block text-[11px] font-medium text-foreground">
            Status Verifikasi
          </label>
          <select
            id="edit-facility-status"
            value={editStatus}
            onChange={(e) => setEditStatus(e.target.value as FacilityVerificationStatus)}
            className="h-8 w-full cursor-pointer rounded-md border border-border bg-background px-2 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
          >
            <option value="verified">Terverifikasi</option>
            <option value="unverified">Belum diverifikasi</option>
          </select>
        </div>

        <div className="space-y-1.5 border-t border-border/60 pt-2">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-medium text-foreground">Koordinat Titik</span>
            <Button
              type="button"
              size="sm"
              variant={isMovingThisFacility ? "default" : "outline"}
              className="h-6 gap-1 px-2 text-[11px]"
              onClick={handleToggleMovePin}
            >
              <MapPin className="h-3 w-3" aria-hidden="true" />
              <span>{isMovingThisFacility ? "Selesai geser" : "Geser di peta"}</span>
            </Button>
          </div>
          {activeLngLat && (
            <p className="font-mono text-[10.5px] text-muted-foreground tabular-nums">
              {activeLngLat[1].toFixed(5)}°, {activeLngLat[0].toFixed(5)}°
            </p>
          )}
          {isMovingThisFacility && (
            <p className="text-[10.5px] leading-snug text-primary">
              Klik peta atau seret pin biru untuk memperbarui lokasi fasilitas.
            </p>
          )}
        </div>

        <div className="space-y-1">
          <label htmlFor="edit-facility-note" className="block text-[11px] font-medium text-foreground">
            Catatan Verifikasi (opsional)
          </label>
          <textarea
            id="edit-facility-note"
            rows={2}
            maxLength={500}
            value={editNote}
            onChange={(e) => setEditNote(e.target.value)}
            placeholder="Rujukan survei lapangan, koreksi nama, atau catatan operasional"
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
    <div className="space-y-3 rounded-lg border border-border/80 bg-surface/60 p-3">
      <div className="space-y-1.5">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="inline-flex items-center gap-1.5 rounded-md border border-border/80 bg-background px-2 py-0.5 text-[11px] font-medium text-foreground">
            <span
              aria-hidden="true"
              className="h-2 w-2 rounded-full"
              style={{ backgroundColor: typeMeta.color }}
            />
            {typeMeta.label}
          </span>
          <span
            className={`rounded-md px-2 py-0.5 text-[10.5px] font-medium ${
              verified ? "bg-success/10 text-success" : "bg-muted text-muted-foreground"
            }`}
          >
            {verified ? "Terverifikasi" : "Belum diverifikasi"}
          </span>
        </div>
        <p className="text-sm font-semibold leading-snug text-foreground">{displayName}</p>
      </div>

      <dl className="space-y-1.5 border-t border-border/60 pt-2 text-[11px]">
        <div className="flex justify-between gap-3">
          <dt className="text-muted-foreground">Desa / Kelurahan</dt>
          <dd className="text-right font-medium text-foreground">
            {villageName ?? "Area penyangga (luar Karawang)"}
          </dd>
        </div>
        <div className="flex justify-between gap-3">
          <dt className="text-muted-foreground">Cakupan Wilayah</dt>
          <dd className="text-right text-foreground">
            {inRegion ? "Dalam Kab. Karawang" : "Luar batas Kab. Karawang"}
          </dd>
        </div>
        {osmRef && (
          <div className="flex justify-between gap-3">
            <dt className="text-muted-foreground">
              {osmRef.startsWith("manual/")
                ? "Rujukan Input"
                : verified
                  ? "Rujukan Resmi"
                  : "Rujukan OSM"}
            </dt>
            <dd className="text-right font-mono text-[10.5px] text-foreground">{osmRef}</dd>
          </div>
        )}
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

      <div className="flex items-center justify-between gap-2 border-t border-border/60 pt-2">
        <DataOriginBadge origin="reported" prototypeSource={!verified} variant="quiet" />
        {manualOverride && (
          <span className="text-[10px] font-medium text-muted-foreground">Diedit manual</span>
        )}
      </div>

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

      {facilityId && (
        <div className="space-y-2 border-t border-border/60 pt-2.5">
          {!user ? (
            <p className="text-[11px] leading-snug text-muted-foreground">
              <Link
                href="/login"
                className="font-medium text-primary underline-offset-2 hover:underline"
              >
                Masuk sebagai Analis atau Admin
              </Link>{" "}
              untuk memverifikasi atau mengubah data fasilitas ini.
            </p>
          ) : !canManageData ? (
            <p className="text-[11px] leading-snug text-muted-foreground">
              Akun Anda hanya memiliki akses baca untuk data fasilitas.
            </p>
          ) : mode === "delete" ? (
            <div className="space-y-2 rounded-md border border-destructive/30 bg-destructive/5 p-2.5">
              <p className="text-[11px] font-medium text-foreground">
                Nonaktifkan fasilitas ini dari peta aktif?
              </p>
              <div className="space-y-1">
                <label
                  htmlFor="deactivate-facility-reason"
                  className="block text-[10.5px] text-muted-foreground"
                >
                  Alasan penonaktifan (opsional)
                </label>
                <input
                  id="deactivate-facility-reason"
                  type="text"
                  maxLength={500}
                  value={deleteReason}
                  onChange={(e) => setDeleteReason(e.target.value)}
                  placeholder="Contoh: Duplikat, sudah tutup, atau titik tidak valid"
                  className="h-7 w-full rounded border border-border bg-background px-2 text-[11px] text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
                />
              </div>
              <div className="flex items-center gap-1.5">
                <Button
                  type="button"
                  size="sm"
                  variant="destructive"
                  className="h-7 flex-1 text-[11px]"
                  disabled={isBusy}
                  onClick={() => void handleConfirmDeactivate()}
                >
                  {deactivateMutation.isPending && (
                    <Loader2 className="mr-1 h-3 w-3 animate-spin" aria-hidden="true" />
                  )}
                  Ya, Nonaktifkan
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
              {!verified ? (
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
                  Batalkan Verifikasi
                </Button>
              )}

              <Button
                type="button"
                size="sm"
                variant="outline"
                className="h-7 gap-1 px-2.5 text-xs"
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
                aria-label="Nonaktifkan fasilitas"
                title="Nonaktifkan fasilitas"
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

interface FacilityCreatePanelProps {
  layerName: string;
}

export function FacilityCreatePanel({ layerName }: FacilityCreatePanelProps) {
  const createMutation = useCreateFacility();
  const mapInteractionMode = useMapStore((s) => s.mapInteractionMode);
  const setInspectedFeature = useMapStore((s) => s.setInspectedFeature);
  const bumpLayerRevision = useMapStore((s) => s.bumpLayerRevision);
  const cancelMapInteraction = useMapStore((s) => s.cancelMapInteraction);

  const [name, setName] = useState("");
  const [facilityType, setFacilityType] = useState<FacilityTypeCode>("clinic");
  const [verificationStatus, setVerificationStatus] =
    useState<FacilityVerificationStatus>("verified");
  const [note, setNote] = useState("");
  const [errorText, setErrorText] = useState<string | null>(null);

  const pickedLngLat =
    mapInteractionMode.kind === "create_facility" ? mapInteractionMode.pickedLngLat : null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pickedLngLat) {
      setErrorText("Klik lokasi fasilitas pada peta terlebih dahulu.");
      return;
    }
    const trimmedName = name.trim();
    if (trimmedName.length < 2) {
      setErrorText("Nama fasilitas minimal 2 karakter.");
      return;
    }

    setErrorText(null);
    try {
      const created = await createMutation.mutateAsync({
        name: trimmedName,
        facility_type: facilityType,
        lon: pickedLngLat[0],
        lat: pickedLngLat[1],
        verification_status: verificationStatus,
        verification_note: note.trim() || null,
      });
      bumpLayerRevision(CRITICAL_FACILITIES_LAYER_SLUG);
      setInspectedFeature(facilityItemToInspectedFeature(created, layerName));
    } catch (err) {
      setErrorText(getErrorMessage(err, "Gagal menambahkan fasilitas baru."));
    }
  };

  return (
    <form onSubmit={(e) => void handleSubmit(e)} className="space-y-3 text-xs">
      <div className="flex items-start justify-between gap-2">
        <div>
          <p className="text-[10px] font-medium uppercase tracking-wide text-muted-foreground">
            Input Manual
          </p>
          <h3 className="text-sm font-semibold text-foreground">Tambah Fasilitas Penting</h3>
        </div>
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="h-6 w-6"
          onClick={cancelMapInteraction}
          aria-label="Tutup form tambah fasilitas"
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
          <span>{pickedLngLat ? "Koordinat terpilih" : "Pilih titik di peta"}</span>
        </div>
        {pickedLngLat ? (
          <p className="mt-1 font-mono text-[10.5px] text-muted-foreground tabular-nums">
            {pickedLngLat[1].toFixed(5)}°, {pickedLngLat[0].toFixed(5)}° (klik ulang atau seret pin
            biru untuk menyesuaikan)
          </p>
        ) : (
          <p className="mt-0.5 text-muted-foreground">
            Klik langsung pada peta untuk meletakkan lokasi fasilitas.
          </p>
        )}
      </div>

      <div className="space-y-1">
        <label htmlFor="create-facility-name" className="block text-[11px] font-medium text-foreground">
          Nama Fasilitas
        </label>
        <input
          id="create-facility-name"
          type="text"
          required
          minLength={2}
          maxLength={200}
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Contoh: Posko Evakuasi Balai Desa Kondangjaya"
          className="h-8 w-full rounded-md border border-border bg-background px-2.5 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
        />
      </div>

      <div className="space-y-1">
        <label htmlFor="create-facility-type" className="block text-[11px] font-medium text-foreground">
          Jenis Fasilitas
        </label>
        <select
          id="create-facility-type"
          value={facilityType}
          onChange={(e) => setFacilityType(e.target.value as FacilityTypeCode)}
          className="h-8 w-full cursor-pointer rounded-md border border-border bg-background px-2 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
        >
          {FACILITY_TYPE_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
      </div>

      <div className="space-y-1">
        <label
          htmlFor="create-facility-status"
          className="block text-[11px] font-medium text-foreground"
        >
          Status Verifikasi
        </label>
        <select
          id="create-facility-status"
          value={verificationStatus}
          onChange={(e) =>
            setVerificationStatus(e.target.value as FacilityVerificationStatus)
          }
          className="h-8 w-full cursor-pointer rounded-md border border-border bg-background px-2 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
        >
          <option value="verified">Terverifikasi</option>
          <option value="unverified">Belum diverifikasi</option>
        </select>
      </div>

      <div className="space-y-1">
        <label htmlFor="create-facility-note" className="block text-[11px] font-medium text-foreground">
          Catatan (opsional)
        </label>
        <textarea
          id="create-facility-note"
          rows={2}
          maxLength={500}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder="Sumber data lapangan atau keterangan kapasitas"
          className="w-full rounded-md border border-border bg-background px-2.5 py-1.5 text-xs text-foreground outline-none focus:border-primary focus:ring-2 focus:ring-primary/20"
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
          disabled={!pickedLngLat || name.trim().length < 2 || createMutation.isPending}
        >
          {createMutation.isPending && (
            <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" aria-hidden="true" />
          )}
          Simpan Fasilitas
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
