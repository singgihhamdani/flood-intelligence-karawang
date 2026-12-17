"use client";

import { useState } from "react";
import { AlertCircle, ChevronDown, ChevronRight, Info, Layers, PanelLeftClose } from "lucide-react";

import { DataStateBoundary } from "@/components/feedback/data-state-boundary";
import { StatusBadge } from "@/components/feedback/status-badge";
import { Button } from "@/components/ui/button";
import type { LayerGroup, LayerGroupCode, MapLayer } from "@/lib/api/types";
import { getDataOriginDescriptor, getStatusDescriptor } from "@/lib/status/registry";
import { cn } from "@/lib/utils";
import { useMapStore } from "@/stores/map-store";

interface LayerManagerPanelProps {
  groups: LayerGroup[];
  layers: MapLayer[];
  isLoading: boolean;
  isError: boolean;
  onRetry: () => void;
}

const DEFAULT_EXPANDED_GROUPS: ReadonlySet<LayerGroupCode> = new Set([
  "administrative",
  "rivers_hydrology",
  "inundation_hotspots",
]);

export function LayerManagerPanel({
  groups,
  layers,
  isLoading,
  isError,
  onRetry,
}: LayerManagerPanelProps) {
  const [groupOpenOverrides, setGroupOpenOverrides] = useState<Record<string, boolean>>({});

  const visibleLayers = useMapStore((s) => s.visibleLayers);
  const layerOpacities = useMapStore((s) => s.layerOpacities);
  const layerLoadErrors = useMapStore((s) => s.layerLoadErrors);
  const selectedLayerSlug = useMapStore((s) => s.selectedLayerSlug);
  const toggleLayer = useMapStore((s) => s.toggleLayer);
  const setLayerOpacity = useMapStore((s) => s.setLayerOpacity);
  const selectLayer = useMapStore((s) => s.selectLayer);
  const setLeftPanelOpen = useMapStore((s) => s.setLeftPanelOpen);

  const isGroupExpanded = (code: LayerGroupCode) =>
    groupOpenOverrides[code] ?? DEFAULT_EXPANDED_GROUPS.has(code);

  const toggleGroup = (code: LayerGroupCode) => {
    setGroupOpenOverrides((prev) => ({
      ...prev,
      [code]: !(prev[code] ?? DEFAULT_EXPANDED_GROUPS.has(code)),
    }));
  };

  const activeCount = Object.values(visibleLayers).filter(Boolean).length;

  return (
    <aside
      aria-label="Manajer Layer Peta"
      className="flex h-full w-64 shrink-0 flex-col border-r border-border bg-background"
    >
      <div className="flex h-10 shrink-0 items-center justify-between border-b border-border px-3">
        <div className="flex items-center gap-2">
          <Layers className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
          <span className="text-xs font-semibold text-foreground">Layer Peta</span>
          {activeCount > 0 && (
            <span className="rounded-full bg-primary/10 px-1.5 py-0.5 text-[10px] font-semibold text-primary tabular-nums">
              {activeCount} aktif
            </span>
          )}
        </div>
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="h-7 w-7 text-muted-foreground"
          onClick={() => setLeftPanelOpen(false)}
          aria-label="Sembunyikan panel layer"
          title="Sembunyikan panel layer"
        >
          <PanelLeftClose className="h-4 w-4" />
        </Button>
      </div>

      <div className="thin-scrollbar min-h-0 flex-1 overflow-y-auto">
        {isLoading ? (
          <div className="p-3">
            <DataStateBoundary state="loading" title="Memuat katalog layer..." />
          </div>
        ) : isError ? (
          <div className="p-3">
            <DataStateBoundary
              state="error"
              title="Gagal memuat /api/v1/layers"
              onRetry={onRetry}
            />
          </div>
        ) : groups.length === 0 ? (
          <div className="p-3">
            <DataStateBoundary
              state="empty"
              title="Belum ada grup layer terdaftar"
              description="Jalankan impor data katalog untuk menampilkan layer peta Karawang."
            />
          </div>
        ) : (
          <div className="divide-y divide-border/70">
            {groups.map((group) => {
              const groupLayers = layers.filter((l) => l.group_code === group.code);
              const expanded = isGroupExpanded(group.code);
              const groupAvailable = groupLayers.filter(
                (l) => l.status === "available" || l.status === "stale",
              ).length;

              return (
                <section key={group.code}>
                  <button
                    type="button"
                    onClick={() => toggleGroup(group.code)}
                    className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-xs font-medium text-foreground transition-colors hover:bg-surface"
                    aria-expanded={expanded}
                  >
                    <span className="flex min-w-0 items-center gap-1.5">
                      {expanded ? (
                        <ChevronDown className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                      ) : (
                        <ChevronRight className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                      )}
                      <span className="truncate">{group.label}</span>
                    </span>
                    <span className="shrink-0 text-[10px] text-muted-foreground tabular-nums">
                      {groupAvailable > 0
                        ? `${groupAvailable}/${groupLayers.length}`
                        : groupLayers.length}
                    </span>
                  </button>

                  {expanded && (
                    <div className="space-y-0.5 bg-surface/40 px-2 pb-2 pt-0.5">
                      {groupLayers.map((layer) => {
                        const canToggle = layer.status === "available" || layer.status === "stale";
                        const isVisible = Boolean(visibleLayers[layer.slug]);
                        const opacity = layerOpacities[layer.slug] ?? layer.default_opacity;
                        const isSelected = selectedLayerSlug === layer.slug;
                        const statusDesc = getStatusDescriptor(layer.status, "dataset");
                        const StatusIcon = statusDesc.icon;
                        const originDesc = getDataOriginDescriptor(layer.data_origin);
                        const highlightBadge =
                          layer.is_demo ||
                          layer.status === "available" ||
                          layer.status === "stale" ||
                          layer.status === "failed";

                        return (
                          <div
                            key={layer.slug}
                            className={cn(
                              "group rounded-md px-2 py-1.5 transition-colors hover:bg-background",
                              isSelected && "bg-accent/70 hover:bg-accent/70",
                            )}
                          >
                            <div className="flex items-start gap-2">
                              <input
                                type="checkbox"
                                checked={isVisible}
                                disabled={!canToggle}
                                onChange={() => toggleLayer(layer.slug)}
                                aria-label={`Tampilkan layer ${layer.name}`}
                                title={
                                  canToggle
                                    ? `Tampilkan atau sembunyikan ${layer.name}`
                                    : (layer.unavailable_reason ?? "Data belum tersedia")
                                }
                                className="mt-0.5 h-3.5 w-3.5 shrink-0 rounded border-input accent-primary disabled:cursor-not-allowed disabled:opacity-50"
                              />
                              <button
                                type="button"
                                onClick={() => selectLayer(layer.slug)}
                                className="min-w-0 flex-1 text-left"
                              >
                                <div
                                  className={cn(
                                    "text-xs leading-snug",
                                    canToggle
                                      ? "font-medium text-foreground"
                                      : "font-normal text-foreground/85",
                                  )}
                                >
                                  {layer.name}
                                </div>
                                <div className="mt-1 space-y-0.5 text-[10px] leading-tight text-muted-foreground">
                                  <div>
                                    {highlightBadge ? (
                                      <StatusBadge
                                        status={layer.is_demo ? "demo" : layer.status}
                                        domain="dataset"
                                        labelOverride={layer.is_demo ? "DEMO DATA" : undefined}
                                        className="px-1.5 py-0 text-[10px]"
                                      />
                                    ) : (
                                      <span className="inline-flex items-center gap-1">
                                        <StatusIcon
                                          className="h-2.5 w-2.5 shrink-0"
                                          aria-hidden="true"
                                        />
                                        <span>{statusDesc.label}</span>
                                      </span>
                                    )}
                                  </div>
                                  <div className="flex items-center gap-1">
                                    <span>{originDesc.label}</span>
                                    {layer.prototype_source && !layer.is_demo && (
                                      <>
                                        <span aria-hidden="true">·</span>
                                        <span className="text-warning">Non-resmi</span>
                                      </>
                                    )}
                                  </div>
                                </div>
                              </button>
                              <button
                                type="button"
                                onClick={() => selectLayer(layer.slug)}
                                className={cn(
                                  "shrink-0 rounded p-1 text-muted-foreground transition-opacity hover:bg-surface hover:text-foreground",
                                  isSelected
                                    ? "opacity-100 text-primary"
                                    : "opacity-60 group-hover:opacity-100",
                                )}
                                aria-label={`Lihat metadata ${layer.name}`}
                                title="Lihat metadata & legenda"
                              >
                                <Info className="h-3.5 w-3.5" />
                              </button>
                            </div>

                            {canToggle && isVisible && (
                              <div className="mt-1.5 flex items-center gap-2 pl-5">
                                <label
                                  htmlFor={`opacity-${layer.slug}`}
                                  className="text-[10px] text-muted-foreground"
                                >
                                  Opasitas
                                </label>
                                <input
                                  id={`opacity-${layer.slug}`}
                                  type="range"
                                  min={10}
                                  max={100}
                                  step={5}
                                  value={Math.round(opacity * 100)}
                                  onChange={(e) =>
                                    setLayerOpacity(layer.slug, Number(e.target.value) / 100)
                                  }
                                  className="h-1 flex-1 accent-primary"
                                />
                                <span className="w-7 text-right text-[10px] text-muted-foreground tabular-nums">
                                  {Math.round(opacity * 100)}%
                                </span>
                              </div>
                            )}

                            {layerLoadErrors[layer.slug] && isVisible && (
                              <div
                                role="alert"
                                className="mt-1 flex items-start gap-1 pl-5 text-[10px] leading-tight text-danger"
                              >
                                <AlertCircle
                                  className="mt-0.5 h-3 w-3 shrink-0"
                                  aria-hidden="true"
                                />
                                <span>{layerLoadErrors[layer.slug]}</span>
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}
                </section>
              );
            })}
          </div>
        )}
      </div>
    </aside>
  );
}
