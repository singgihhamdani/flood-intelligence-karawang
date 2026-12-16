"use client";

import { useState } from "react";
import { ChevronDown, ChevronRight, Info, Layers, PanelLeftClose } from "lucide-react";

import { DataOriginBadge } from "@/components/feedback/data-origin-badge";
import { DataStateBoundary } from "@/components/feedback/data-state-boundary";
import { StatusBadge } from "@/components/feedback/status-badge";
import { Button } from "@/components/ui/button";
import type { LayerGroup, MapLayer } from "@/lib/api/types";
import { cn } from "@/lib/utils";
import { useMapStore } from "@/stores/map-store";

interface LayerManagerPanelProps {
  groups: LayerGroup[];
  layers: MapLayer[];
  isLoading: boolean;
  isError: boolean;
  onRetry: () => void;
}

export function LayerManagerPanel({
  groups,
  layers,
  isLoading,
  isError,
  onRetry,
}: LayerManagerPanelProps) {
  const [collapsedGroups, setCollapsedGroups] = useState<Record<string, boolean>>({});

  const visibleLayers = useMapStore((s) => s.visibleLayers);
  const layerOpacities = useMapStore((s) => s.layerOpacities);
  const selectedLayerSlug = useMapStore((s) => s.selectedLayerSlug);
  const toggleLayer = useMapStore((s) => s.toggleLayer);
  const setLayerOpacity = useMapStore((s) => s.setLayerOpacity);
  const selectLayer = useMapStore((s) => s.selectLayer);
  const setLeftPanelOpen = useMapStore((s) => s.setLeftPanelOpen);

  const toggleGroup = (code: string) => {
    setCollapsedGroups((prev) => ({ ...prev, [code]: !prev[code] }));
  };

  const activeCount = Object.values(visibleLayers).filter(Boolean).length;
  const availableCount = layers.filter(
    (l) => l.status === "available" || l.status === "stale",
  ).length;

  return (
    <aside
      aria-label="Manajer Layer Peta"
      className="flex h-full w-72 shrink-0 flex-col border-r border-border bg-background"
    >
      <div className="flex h-11 shrink-0 items-center justify-between border-b border-border px-3">
        <div className="flex items-center gap-2">
          <Layers className="h-4 w-4 text-primary" aria-hidden="true" />
          <span className="text-xs font-semibold text-foreground">Layer Peta (9 Grup)</span>
          <span className="rounded bg-surface px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground tabular-nums">
            {activeCount} aktif · {availableCount}/{layers.length} siap
          </span>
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

      <div className="min-h-0 flex-1 overflow-y-auto p-2">
        {isLoading ? (
          <DataStateBoundary state="loading" title="Memuat katalog layer..." />
        ) : isError ? (
          <DataStateBoundary state="error" title="Gagal memuat /api/v1/layers" onRetry={onRetry} />
        ) : (
          <div className="space-y-1.5">
            {groups.map((group) => {
              const groupLayers = layers.filter((l) => l.group_code === group.code);
              const isCollapsed = Boolean(collapsedGroups[group.code]);
              const groupAvailable = groupLayers.filter(
                (l) => l.status === "available" || l.status === "stale",
              ).length;

              return (
                <div
                  key={group.code}
                  className="overflow-hidden rounded-md border border-border bg-surface/60"
                >
                  <button
                    type="button"
                    onClick={() => toggleGroup(group.code)}
                    className="flex w-full items-center justify-between gap-2 px-2.5 py-2 text-left text-xs font-semibold text-foreground hover:bg-surface"
                    aria-expanded={!isCollapsed}
                  >
                    <span className="flex min-w-0 items-center gap-1.5">
                      {isCollapsed ? (
                        <ChevronRight className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                      ) : (
                        <ChevronDown className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                      )}
                      <span className="truncate">{group.label}</span>
                    </span>
                    <span className="shrink-0 text-[10px] font-normal text-muted-foreground tabular-nums">
                      {groupAvailable}/{groupLayers.length}
                    </span>
                  </button>

                  {!isCollapsed && (
                    <div className="divide-y divide-border border-t border-border bg-background">
                      {groupLayers.map((layer) => {
                        const canToggle = layer.status === "available" || layer.status === "stale";
                        const isVisible = Boolean(visibleLayers[layer.slug]);
                        const opacity = layerOpacities[layer.slug] ?? layer.default_opacity;
                        const isSelected = selectedLayerSlug === layer.slug;

                        return (
                          <div
                            key={layer.slug}
                            className={cn(
                              "space-y-1.5 px-2.5 py-2 transition-colors",
                              isSelected && "bg-accent/50",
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
                                className="mt-0.5 h-3.5 w-3.5 shrink-0 rounded border-input accent-primary disabled:cursor-not-allowed disabled:opacity-40"
                              />
                              <button
                                type="button"
                                onClick={() => selectLayer(layer.slug)}
                                className="min-w-0 flex-1 text-left"
                              >
                                <div className="text-xs font-medium leading-snug text-foreground hover:text-primary">
                                  {layer.name}
                                </div>
                              </button>
                              <button
                                type="button"
                                onClick={() => selectLayer(layer.slug)}
                                className="shrink-0 rounded p-0.5 text-muted-foreground hover:bg-surface hover:text-foreground"
                                aria-label={`Lihat metadata ${layer.name}`}
                                title="Lihat metadata & legenda"
                              >
                                <Info className="h-3.5 w-3.5" />
                              </button>
                            </div>

                            <div className="flex flex-wrap items-center gap-1 pl-5">
                              <StatusBadge
                                status={layer.status}
                                className="px-1.5 py-0 text-[10px]"
                              />
                              <DataOriginBadge
                                origin={layer.data_origin}
                                prototypeSource={layer.prototype_source}
                                className="[&>span]:px-1.5 [&>span]:py-0 [&>span]:text-[10px]"
                              />
                            </div>

                            {canToggle && isVisible && (
                              <div className="flex items-center gap-2 pl-5 pt-0.5">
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
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </aside>
  );
}
