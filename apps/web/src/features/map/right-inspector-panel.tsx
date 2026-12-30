"use client";

import Link from "next/link";
import { AlertTriangle, ArrowUpRight, Building2, Crosshair, FileText, X } from "lucide-react";

import { DataOriginBadge } from "@/components/feedback/data-origin-badge";
import { DataStateBoundary } from "@/components/feedback/data-state-boundary";
import { StatusBadge } from "@/components/feedback/status-badge";
import { Button } from "@/components/ui/button";
import { CRITICAL_FACILITIES_LAYER_SLUG } from "@/features/map/facility-filters";
import {
  FacilityCreatePanel,
  FacilityInspectorCard,
} from "@/features/map/facility-inspector-card";
import {
  FLOOD_EVENTS_LAYER_SLUG,
  FloodEventCreatePanel,
  FloodEventInspectorCard,
} from "@/features/map/flood-event-inspector-card";
import {
  OPEN_BUILDINGS_DEFAULT_HEIGHT_M,
  OPEN_BUILDINGS_LAYER_SLUG,
} from "@/features/map/terrain-3d";
import type { MapLayer } from "@/lib/api/types";
import { formatWibDateTime } from "@/lib/format";
import { useMapStore } from "@/stores/map-store";

interface RightInspectorPanelProps {
  layers: MapLayer[];
}

export function RightInspectorPanel({ layers }: RightInspectorPanelProps) {
  const selectedLayerSlug = useMapStore((s) => s.selectedLayerSlug);
  const inspectedFeature = useMapStore((s) => s.inspectedFeature);
  const mapInteractionMode = useMapStore((s) => s.mapInteractionMode);
  const activeTab = useMapStore((s) => s.rightPanelTab);
  const setInspectedFeature = useMapStore((s) => s.setInspectedFeature);
  const setRightPanelOpen = useMapStore((s) => s.setRightPanelOpen);
  const setActiveTab = useMapStore((s) => s.setRightPanelTab);

  const selectedLayer = layers.find((l) => l.slug === selectedLayerSlug) ?? layers[0] ?? null;
  const facilitiesLayerName =
    layers.find((l) => l.slug === CRITICAL_FACILITIES_LAYER_SLUG)?.name ??
    "Fasilitas Penting (Sekolah, RS, Puskesmas, Kantor)";
  const floodEventsLayerName =
    layers.find((l) => l.slug === FLOOD_EVENTS_LAYER_SLUG)?.name ??
    "Kejadian Banjir Historis (BPBD & Manual)";

  return (
    <aside
      aria-label="Panel Metadata Layer dan Inspector Fitur"
      className="flex h-full w-80 shrink-0 flex-col border-l border-border/70 bg-background"
    >
      <div className="flex h-11 shrink-0 items-center justify-between border-b border-border/60 px-2.5">
        <div className="flex items-center gap-1" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "metadata"}
            onClick={() => setActiveTab("metadata")}
            className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
              activeTab === "metadata"
                ? "bg-accent text-accent-foreground"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            <FileText className="h-3.5 w-3.5" aria-hidden="true" />
            Metadata
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "inspector"}
            onClick={() => setActiveTab("inspector")}
            className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
              activeTab === "inspector"
                ? "bg-accent text-accent-foreground"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            <Crosshair className="h-3.5 w-3.5" aria-hidden="true" />
            Inspector
            {inspectedFeature ||
            mapInteractionMode.kind === "create_facility" ||
            mapInteractionMode.kind === "create_flood_event" ? (
              <span className="h-1.5 w-1.5 rounded-full bg-primary" aria-hidden="true" />
            ) : null}
          </button>
        </div>

        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="h-7 w-7 text-muted-foreground"
          onClick={() => setRightPanelOpen(false)}
          aria-label="Tutup panel detail"
          title="Tutup panel detail"
        >
          <X className="h-4 w-4" />
        </Button>
      </div>

      <div className="thin-scrollbar min-h-0 flex-1 overflow-y-auto px-4 py-3.5">
        {activeTab === "metadata" ? (
          selectedLayer ? (
            <div className="divide-y divide-border/70 text-xs">
              <div className="space-y-2 pb-3.5">
                <h2 className="text-sm font-semibold leading-snug text-foreground">
                  {selectedLayer.name}
                </h2>
                <div className="flex flex-wrap items-center gap-1.5">
                  {selectedLayer.status !== "available" && (
                    <StatusBadge status={selectedLayer.status} domain="dataset" />
                  )}
                  <DataOriginBadge
                    origin={selectedLayer.data_origin}
                    prototypeSource={selectedLayer.prototype_source}
                  />
                </div>
                {selectedLayer.unavailable_reason && (
                  <p className="border-l-2 border-warning bg-warning/5 px-2.5 py-1.5 text-[11px] leading-relaxed text-foreground">
                    {selectedLayer.unavailable_reason}
                  </p>
                )}
              </div>

              <dl className="space-y-2.5 py-3.5 text-[11px]">
                <div>
                  <dt className="text-muted-foreground">Penyedia / Sumber</dt>
                  <dd className="mt-0.5 font-medium text-foreground">
                    {selectedLayer.source_provider}
                  </dd>
                </div>
                {selectedLayer.source_reference && (
                  <div>
                    <dt className="text-muted-foreground">Rujukan</dt>
                    <dd className="mt-0.5 font-mono text-[10px] text-foreground">
                      {selectedLayer.source_reference}
                    </dd>
                  </div>
                )}
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <dt className="text-muted-foreground">Periode</dt>
                    <dd className="mt-0.5 text-foreground">{selectedLayer.period_note}</dd>
                  </div>
                  <div>
                    <dt className="text-muted-foreground">Pembaruan</dt>
                    <dd className="mt-0.5 text-foreground tabular-nums">
                      {formatWibDateTime(selectedLayer.updated_at)}
                    </dd>
                  </div>
                </div>
                <div>
                  <dt className="text-muted-foreground">Resolusi / Skala</dt>
                  <dd className="mt-0.5 text-foreground">{selectedLayer.resolution_note}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Lisensi &amp; Visibilitas</dt>
                  <dd className="mt-0.5 text-foreground">
                    {selectedLayer.license} ·{" "}
                    <span className="font-mono text-[10px] text-muted-foreground">
                      {selectedLayer.visibility}
                    </span>
                  </dd>
                </div>
                {selectedLayer.layer_type === "vector_tiles" && (
                  <div>
                    <dt className="text-muted-foreground">Tinggi Ekstrusi 3D Default</dt>
                    <dd className="mt-0.5 text-foreground tabular-nums">
                      {(typeof selectedLayer.source_config.extrusion_height_m === "number"
                        ? selectedLayer.source_config.extrusion_height_m
                        : OPEN_BUILDINGS_DEFAULT_HEIGHT_M
                      )
                        .toString()
                        .replace(".", ",")}{" "}
                      m (indikatif · bukan LiDAR)
                    </dd>
                  </div>
                )}
              </dl>

              <div className="space-y-2 py-3.5">
                <div className="text-[11px] font-semibold text-foreground">
                  Legenda: {selectedLayer.legend.title}
                  {selectedLayer.legend.unit ? ` (${selectedLayer.legend.unit})` : ""}
                </div>
                <ul className="space-y-1.5">
                  {selectedLayer.legend.items.map((item) => (
                    <li key={item.label} className="flex items-center gap-2 text-[11px]">
                      <span
                        className={
                          item.swatch === "line"
                            ? "inline-block h-0.5 w-4 shrink-0"
                            : item.swatch === "point"
                              ? "inline-block h-2.5 w-2.5 shrink-0 rounded-full"
                              : "inline-block h-2.5 w-3.5 shrink-0 rounded-xs border border-black/15"
                        }
                        style={{ backgroundColor: item.color }}
                      />
                      <span className="text-foreground">{item.label}</span>
                    </li>
                  ))}
                </ul>
              </div>

              <div className="pt-3.5 text-[11px]">
                <div className="inline-flex items-center gap-1.5 font-semibold text-foreground">
                  <AlertTriangle className="h-3.5 w-3.5 text-warning" aria-hidden="true" />
                  <span>Keterbatasan Data</span>
                </div>
                <p className="mt-1 leading-relaxed text-muted-foreground">
                  {selectedLayer.limitations}
                </p>
              </div>
            </div>
          ) : (
            <DataStateBoundary
              state="empty"
              title="Belum ada layer dipilih"
              description="Klik salah satu layer pada panel kiri untuk melihat metadata dan legenda."
            />
          )
        ) : mapInteractionMode.kind === "create_facility" ? (
          <FacilityCreatePanel layerName={facilitiesLayerName} />
        ) : mapInteractionMode.kind === "create_flood_event" ? (
          <FloodEventCreatePanel layerName={floodEventsLayerName} />
        ) : inspectedFeature ? (
          <div className="space-y-3 text-xs">
            <div className="flex items-start justify-between gap-2">
              <div>
                <p className="text-[10px] font-medium uppercase tracking-wide text-muted-foreground">
                  Fitur Terpilih
                </p>
                <h3 className="text-sm font-semibold text-foreground">
                  {inspectedFeature.layerName}
                </h3>
              </div>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className="h-6 w-6"
                onClick={() => setInspectedFeature(null)}
                aria-label="Hapus pilihan fitur"
              >
                <X className="h-3.5 w-3.5" />
              </Button>
            </div>

            {inspectedFeature.lngLat && (
              <div className="rounded-md bg-surface px-2.5 py-1.5 text-[11px] text-muted-foreground tabular-nums">
                Koordinat:{" "}
                <span className="font-medium text-foreground">
                  {inspectedFeature.lngLat[1].toFixed(5)}°, {inspectedFeature.lngLat[0].toFixed(5)}°
                </span>
              </div>
            )}

            {inspectedFeature.layerSlug === "karawang-inundation-hotspots" &&
              typeof inspectedFeature.properties.id === "string" && (
                <div className="rounded-md border border-primary/25 bg-primary/5 p-2.5 space-y-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    {typeof inspectedFeature.properties.evidence_class === "string" && (
                      <StatusBadge
                        status={inspectedFeature.properties.evidence_class}
                        domain="evidence"
                      />
                    )}
                    {typeof inspectedFeature.properties.review_status === "string" && (
                      <StatusBadge
                        status={inspectedFeature.properties.review_status}
                        domain="review"
                      />
                    )}
                  </div>
                  <p className="text-[11px] leading-snug text-muted-foreground">
                    {String(inspectedFeature.properties.frequency_label ?? "")} — statistik
                    observasi deskriptif, bukan probabilitas banjir.
                  </p>
                  <Button asChild size="sm" className="h-7 w-full text-xs">
                    <Link
                      href={`/hotspots?selected=${encodeURIComponent(inspectedFeature.properties.id)}`}
                    >
                      Buka Detail &amp; Review
                      <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                    </Link>
                  </Button>
                </div>
              )}

            {inspectedFeature.layerSlug === "karawang-sempadan-sungai-rtrw" && (
              <div className="space-y-2 rounded-md border border-teal-600/30 bg-teal-50/70 p-2.5 text-[11px] dark:bg-teal-950/30">
                <div className="flex flex-wrap items-center justify-between gap-1.5">
                  <span className="font-semibold text-teal-800 dark:text-teal-300">
                    {String(inspectedFeature.properties.sempadan_label ?? "Sempadan Sungai")} (
                    {String(inspectedFeature.properties.ksmpdn_code ?? "K09B")})
                  </span>
                  <DataOriginBadge origin="reported" prototypeSource={false} />
                </div>
                <dl className="space-y-1">
                  <div className="flex justify-between gap-2">
                    <dt className="text-muted-foreground">Pola Ruang</dt>
                    <dd className="text-right font-medium text-foreground">
                      {String(inspectedFeature.properties.pola_ruang ?? "—")}
                    </dd>
                  </div>
                  {inspectedFeature.properties.wadmkc ? (
                    <div className="flex justify-between gap-2">
                      <dt className="text-muted-foreground">Kecamatan</dt>
                      <dd className="text-right font-medium text-foreground">
                        {String(inspectedFeature.properties.wadmkc)}
                      </dd>
                    </div>
                  ) : null}
                  {typeof inspectedFeature.properties.area_ha_calc === "number" ? (
                    <div className="flex justify-between gap-2">
                      <dt className="text-muted-foreground">Luas Poligon</dt>
                      <dd className="text-right font-medium text-foreground tabular-nums">
                        {inspectedFeature.properties.area_ha_calc.toLocaleString("id-ID", {
                          maximumFractionDigits: 2,
                        })}{" "}
                        ha
                      </dd>
                    </div>
                  ) : null}
                  {inspectedFeature.properties.remark ? (
                    <div className="pt-1 text-[10px] leading-snug text-muted-foreground">
                      Catatan RTRW: {String(inspectedFeature.properties.remark)}
                    </div>
                  ) : null}
                </dl>
                <p className="border-t border-teal-600/20 pt-1.5 text-[10px] leading-snug text-muted-foreground">
                  Zona ketentuan khusus resmi Rencana Pola Ruang RTRW Kabupaten Karawang 2025
                  (skala 1:50.000), bukan batas fisik genangan hidrodinamika.
                </p>
              </div>
            )}

            {inspectedFeature.layerSlug === OPEN_BUILDINGS_LAYER_SLUG && (
              <div className="space-y-1 rounded-md border border-warning/35 bg-warning/5 p-2.5 text-[11px] leading-snug text-foreground">
                <div className="inline-flex items-center gap-1.5 font-semibold">
                  <Building2 className="h-3.5 w-3.5 text-warning" aria-hidden="true" />
                  <span>Bangunan 3D — Tinggi Default Berlabel</span>
                </div>
                <p className="text-muted-foreground">
                  Estimasi tapak bangunan ML (Google Open Buildings v3, non-resmi). Tinggi ekstrusi
                  3D memakai nilai default indikatif{" "}
                  <strong className="text-foreground tabular-nums">
                    {OPEN_BUILDINGS_DEFAULT_HEIGHT_M.toString().replace(".", ",")} m
                  </strong>{" "}
                  (bukan hasil LiDAR atau survei lapangan).
                </p>
              </div>
            )}

            {inspectedFeature.layerSlug === CRITICAL_FACILITIES_LAYER_SLUG && (
              <FacilityInspectorCard
                key={String(inspectedFeature.properties.id ?? "facility")}
                feature={inspectedFeature}
              />
            )}

            {inspectedFeature.layerSlug === FLOOD_EVENTS_LAYER_SLUG && (
              <FloodEventInspectorCard
                key={String(inspectedFeature.properties.id ?? "flood-event")}
                feature={inspectedFeature}
              />
            )}

            {inspectedFeature.layerSlug === CRITICAL_FACILITIES_LAYER_SLUG ? (
              <details className="group rounded-md border border-border/60 px-2.5 py-1.5 text-[11px]">
                <summary className="cursor-pointer select-none font-medium text-muted-foreground hover:text-foreground">
                  Atribut teknis mentah
                </summary>
                <dl className="mt-2 divide-y divide-border/60">
                  {Object.entries(inspectedFeature.properties).map(([key, val]) => (
                    <div key={key} className="flex justify-between gap-3 py-1">
                      <dt className="font-medium text-muted-foreground">{key}</dt>
                      <dd className="break-all text-right font-mono text-[10px] text-foreground tabular-nums">
                        {String(val ?? "—")}
                      </dd>
                    </div>
                  ))}
                </dl>
              </details>
            ) : (
              <dl className="divide-y divide-border/70 text-[11px]">
                {Object.entries(inspectedFeature.properties).map(([key, val]) => (
                  <div key={key} className="flex justify-between gap-3 py-1.5">
                    <dt className="font-medium text-muted-foreground">{key}</dt>
                    <dd className="text-right text-foreground tabular-nums">
                      {String(val ?? "—")}
                    </dd>
                  </div>
                ))}
              </dl>
            )}
          </div>
        ) : (
          <DataStateBoundary
            state="empty"
            title="Belum ada fitur yang diinspeksi"
            description="Klik poligon, garis, atau titik pada layer peta yang aktif untuk melihat atribut, bukti, dan metadata fitur tersebut."
          />
        )}
      </div>
    </aside>
  );
}
