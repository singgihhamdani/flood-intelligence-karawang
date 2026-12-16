"use client";

import { Crosshair, FileText, PanelRightClose, X } from "lucide-react";

import { DataOriginBadge } from "@/components/feedback/data-origin-badge";
import { DataStateBoundary } from "@/components/feedback/data-state-boundary";
import { StatusBadge } from "@/components/feedback/status-badge";
import { Button } from "@/components/ui/button";
import type { MapLayer } from "@/lib/api/types";
import { formatWibDateTime } from "@/lib/format";
import { useMapStore } from "@/stores/map-store";

interface RightInspectorPanelProps {
  layers: MapLayer[];
}

export function RightInspectorPanel({ layers }: RightInspectorPanelProps) {
  const selectedLayerSlug = useMapStore((s) => s.selectedLayerSlug);
  const inspectedFeature = useMapStore((s) => s.inspectedFeature);
  const activeTab = useMapStore((s) => s.rightPanelTab);
  const setInspectedFeature = useMapStore((s) => s.setInspectedFeature);
  const setRightPanelOpen = useMapStore((s) => s.setRightPanelOpen);
  const setActiveTab = useMapStore((s) => s.setRightPanelTab);

  const selectedLayer = layers.find((l) => l.slug === selectedLayerSlug) ?? layers[0] ?? null;

  const effectiveTab = activeTab;

  return (
    <aside
      aria-label="Panel Metadata Layer dan Inspector Fitur"
      className="flex h-full w-76 shrink-0 flex-col border-l border-border bg-background"
    >
      <div className="flex h-11 shrink-0 items-center justify-between border-b border-border px-2.5">
        <div className="flex items-center gap-1" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={effectiveTab === "metadata"}
            onClick={() => setActiveTab("metadata")}
            className={`inline-flex items-center gap-1.5 rounded px-2 py-1 text-xs font-medium transition-colors ${
              effectiveTab === "metadata"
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
            aria-selected={effectiveTab === "inspector"}
            onClick={() => setActiveTab("inspector")}
            className={`inline-flex items-center gap-1.5 rounded px-2 py-1 text-xs font-medium transition-colors ${
              effectiveTab === "inspector"
                ? "bg-accent text-accent-foreground"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            <Crosshair className="h-3.5 w-3.5" aria-hidden="true" />
            Inspector
            {inspectedFeature && (
              <span className="h-1.5 w-1.5 rounded-full bg-primary" aria-hidden="true" />
            )}
          </button>
        </div>

        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="h-7 w-7 text-muted-foreground"
          onClick={() => setRightPanelOpen(false)}
          aria-label="Sembunyikan panel kanan"
          title="Sembunyikan panel kanan"
        >
          <PanelRightClose className="h-4 w-4" />
        </Button>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto p-3">
        {effectiveTab === "metadata" ? (
          selectedLayer ? (
            <div className="space-y-3 text-xs">
              <div className="space-y-1.5">
                <h2 className="text-sm font-semibold leading-snug text-foreground">
                  {selectedLayer.name}
                </h2>
                <div className="flex flex-wrap items-center gap-1.5">
                  <StatusBadge status={selectedLayer.status} />
                  <DataOriginBadge
                    origin={selectedLayer.data_origin}
                    prototypeSource={selectedLayer.prototype_source}
                  />
                </div>
              </div>

              {selectedLayer.unavailable_reason && (
                <DataStateBoundary
                  state="unavailable"
                  title="Layer belum aktif di peta"
                  description={selectedLayer.unavailable_reason}
                />
              )}

              <dl className="space-y-2 rounded-md border border-border bg-surface p-2.5 text-[11px]">
                <div>
                  <dt className="text-muted-foreground">Penyedia / Sumber</dt>
                  <dd className="font-medium text-foreground">{selectedLayer.source_provider}</dd>
                </div>
                {selectedLayer.source_reference && (
                  <div>
                    <dt className="text-muted-foreground">Rujukan</dt>
                    <dd className="font-mono text-[10px] text-foreground">
                      {selectedLayer.source_reference}
                    </dd>
                  </div>
                )}
                <div>
                  <dt className="text-muted-foreground">Resolusi / Skala</dt>
                  <dd className="text-foreground">{selectedLayer.resolution_note}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Periode</dt>
                  <dd className="text-foreground">{selectedLayer.period_note}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Lisensi &amp; Visibilitas</dt>
                  <dd className="text-foreground">
                    {selectedLayer.license} · <code>{selectedLayer.visibility}</code>
                  </dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Pembaruan</dt>
                  <dd className="text-foreground tabular-nums">
                    {formatWibDateTime(selectedLayer.updated_at)}
                  </dd>
                </div>
              </dl>

              <div className="space-y-1.5 rounded-md border border-border bg-background p-2.5">
                <div className="text-[11px] font-semibold text-foreground">
                  Legenda: {selectedLayer.legend.title}
                  {selectedLayer.legend.unit ? ` (${selectedLayer.legend.unit})` : ""}
                </div>
                <ul className="space-y-1">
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

              <div className="rounded-md border border-warning/30 bg-warning/5 p-2.5 text-[11px]">
                <div className="font-semibold text-foreground">Keterbatasan Data</div>
                <p className="mt-0.5 leading-relaxed text-muted-foreground">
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
        ) : inspectedFeature ? (
          <div className="space-y-3 text-xs">
            <div className="flex items-start justify-between gap-2">
              <div>
                <p className="text-[10px] font-medium uppercase text-muted-foreground">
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
              <div className="rounded-md border border-border bg-surface px-2.5 py-1.5 text-[11px] tabular-nums">
                Koordinat: {inspectedFeature.lngLat[1].toFixed(5)}°,{" "}
                {inspectedFeature.lngLat[0].toFixed(5)}°
              </div>
            )}

            <dl className="divide-y divide-border rounded-md border border-border bg-background text-[11px]">
              {Object.entries(inspectedFeature.properties).map(([key, val]) => (
                <div key={key} className="flex justify-between gap-2 px-2.5 py-1.5">
                  <dt className="font-medium text-muted-foreground">{key}</dt>
                  <dd className="text-right text-foreground tabular-nums">{String(val ?? "—")}</dd>
                </div>
              ))}
            </dl>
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
