"use client";

import { useMemo, useState } from "react";
import {
  AlertCircle,
  ChevronRight,
  Clock,
  Info,
  Layers,
  PanelLeftClose,
  Search,
  X,
  XCircle,
} from "lucide-react";

import { DataOriginBadge } from "@/components/feedback/data-origin-badge";
import { DataStateBoundary } from "@/components/feedback/data-state-boundary";
import { StatusBadge } from "@/components/feedback/status-badge";
import { Button } from "@/components/ui/button";
import {
  CRITICAL_FACILITIES_LAYER_SLUG,
  FACILITY_CATEGORIES,
} from "@/features/map/facility-filters";
import type { LayerGroup, LayerGroupCode, MapLayer } from "@/lib/api/types";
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

/**
 * Renders a compact 10px visual swatch derived from the layer's canonical legend
 * so users can immediately associate each tree row with its symbol on the map.
 */
function LayerSwatch({ layer, active }: { layer: MapLayer; active: boolean }) {
  const items = layer.legend?.items ?? [];
  const primary = items[0];
  const color = primary?.color ?? "#64748B";
  const dimClass = active ? "opacity-100" : "opacity-55 group-hover:opacity-90";

  if (layer.layer_type === "raster_tiles" && items.length >= 2) {
    const endColor = items[items.length - 1]?.color ?? color;
    return (
      <span
        aria-hidden="true"
        className={cn(
          "mt-[5px] inline-block h-2.5 w-2.5 shrink-0 rounded-[3px] ring-1 ring-black/10 transition-opacity",
          dimClass,
        )}
        style={{ background: `linear-gradient(135deg, ${color}, ${endColor})` }}
      />
    );
  }

  if (primary?.swatch === "line") {
    return (
      <span
        aria-hidden="true"
        className={cn("mt-2 inline-flex w-2.5 shrink-0 items-center transition-opacity", dimClass)}
      >
        <span className="h-[2px] w-full rounded-full" style={{ backgroundColor: color }} />
      </span>
    );
  }

  if (primary?.swatch === "point") {
    return (
      <span
        aria-hidden="true"
        className={cn(
          "mt-[5px] inline-block h-2.5 w-2.5 shrink-0 rounded-full ring-1 ring-black/15 transition-opacity",
          dimClass,
        )}
        style={{ backgroundColor: color }}
      />
    );
  }

  return (
    <span
      aria-hidden="true"
      className={cn(
        "mt-[5px] inline-block h-2.5 w-2.5 shrink-0 rounded-[3px] ring-1 ring-black/15 transition-opacity",
        dimClass,
      )}
      style={{ backgroundColor: color }}
    />
  );
}

export function LayerManagerPanel({
  groups,
  layers,
  isLoading,
  isError,
  onRetry,
}: LayerManagerPanelProps) {
  const [groupOpenOverrides, setGroupOpenOverrides] = useState<Record<string, boolean>>({});
  const [filterQuery, setFilterQuery] = useState("");
  const [onlyActive, setOnlyActive] = useState(false);

  const visibleLayers = useMapStore((s) => s.visibleLayers);
  const layerOpacities = useMapStore((s) => s.layerOpacities);
  const layerLoadErrors = useMapStore((s) => s.layerLoadErrors);
  const selectedLayerSlug = useMapStore((s) => s.selectedLayerSlug);
  const rightPanelOpen = useMapStore((s) => s.rightPanelOpen);
  const rightPanelTab = useMapStore((s) => s.rightPanelTab);
  const facilityCategories = useMapStore((s) => s.facilityCategories);
  const facilityWithinRegionOnly = useMapStore((s) => s.facilityWithinRegionOnly);
  const toggleLayer = useMapStore((s) => s.toggleLayer);
  const setLayerOpacity = useMapStore((s) => s.setLayerOpacity);
  const toggleFacilityCategory = useMapStore((s) => s.toggleFacilityCategory);
  const setAllFacilityCategories = useMapStore((s) => s.setAllFacilityCategories);
  const setFacilityWithinRegionOnly = useMapStore((s) => s.setFacilityWithinRegionOnly);
  const selectLayer = useMapStore((s) => s.selectLayer);
  const setLeftPanelOpen = useMapStore((s) => s.setLeftPanelOpen);

  const normalizedQuery = filterQuery.trim().toLowerCase();
  const isFiltering = normalizedQuery.length > 0 || onlyActive;

  const isGroupExpanded = (code: LayerGroupCode) => {
    if (isFiltering) {
      return true;
    }
    return groupOpenOverrides[code] ?? DEFAULT_EXPANDED_GROUPS.has(code);
  };

  const toggleGroup = (code: LayerGroupCode) => {
    setGroupOpenOverrides((prev) => ({
      ...prev,
      [code]: !(prev[code] ?? DEFAULT_EXPANDED_GROUPS.has(code)),
    }));
  };

  const activeCount = useMemo(
    () => layers.filter((l) => Boolean(visibleLayers[l.slug])).length,
    [layers, visibleLayers],
  );

  const filteredGroups = useMemo(() => {
    return groups
      .map((group) => {
        const allInGroup = layers.filter((l) => l.group_code === group.code);
        const matched = allInGroup.filter((layer) => {
          if (onlyActive && !visibleLayers[layer.slug]) {
            return false;
          }
          if (!normalizedQuery) {
            return true;
          }
          return (
            layer.name.toLowerCase().includes(normalizedQuery) ||
            layer.source_provider.toLowerCase().includes(normalizedQuery) ||
            group.label.toLowerCase().includes(normalizedQuery)
          );
        });
        return { group, allInGroup, matched };
      })
      .filter(({ matched }) => (!isFiltering ? true : matched.length > 0));
  }, [groups, layers, onlyActive, visibleLayers, normalizedQuery, isFiltering]);

  return (
    <aside
      aria-label="Manajer Layer Peta"
      className="flex h-full w-64 shrink-0 flex-col border-r border-border/70 bg-background select-none"
    >
      {/* Panel Header */}
      <div className="flex h-11 shrink-0 items-center justify-between border-b border-border/60 px-3">
        <div className="flex items-center gap-2">
          <Layers className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
          <span className="text-xs font-semibold tracking-tight text-foreground">Layer Peta</span>
          {activeCount > 0 && (
            <button
              type="button"
              onClick={() => setOnlyActive((prev) => !prev)}
              aria-pressed={onlyActive}
              title={
                onlyActive
                  ? "Tampilkan seluruh grup layer"
                  : "Filter hanya layer yang sedang aktif di peta"
              }
              className={cn(
                "rounded-full px-1.5 py-0.5 text-[10px] font-medium tabular-nums transition-colors",
                onlyActive
                  ? "bg-primary text-primary-foreground"
                  : "bg-primary/10 text-primary hover:bg-primary/15",
              )}
            >
              {activeCount} aktif
            </button>
          )}
        </div>
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="h-7 w-7 text-muted-foreground hover:text-foreground"
          onClick={() => setLeftPanelOpen(false)}
          aria-label="Sembunyikan panel layer"
          title="Sembunyikan panel layer"
        >
          <PanelLeftClose className="h-4 w-4" />
        </Button>
      </div>

      {/* Quick Filter Input */}
      {!isLoading && !isError && groups.length > 0 && (
        <div className="shrink-0 border-b border-border/50 px-2.5 py-2">
          <div className="relative flex items-center">
            <Search
              className="pointer-events-none absolute left-2 h-3 w-3 text-muted-foreground/75"
              aria-hidden="true"
            />
            <input
              type="text"
              value={filterQuery}
              onChange={(e) => setFilterQuery(e.target.value)}
              placeholder="Filter layer..."
              aria-label="Filter daftar layer peta"
              className="h-7 w-full rounded-md border border-transparent bg-surface/85 pl-6 pr-6 text-[11px] text-foreground placeholder:text-muted-foreground/75 transition-colors focus:border-border focus:bg-background focus:outline-none"
            />
            {filterQuery && (
              <button
                type="button"
                onClick={() => setFilterQuery("")}
                aria-label="Bersihkan filter layer"
                className="absolute right-1.5 rounded p-0.5 text-muted-foreground hover:text-foreground"
              >
                <X className="h-3 w-3" />
              </button>
            )}
          </div>
        </div>
      )}

      {/* Unified Layer Tree */}
      <div className="thin-scrollbar min-h-0 flex-1 overflow-y-auto px-1.5 py-1.5">
        {isLoading ? (
          <div className="p-2">
            <DataStateBoundary state="loading" title="Memuat katalog layer..." />
          </div>
        ) : isError ? (
          <div className="p-2">
            <DataStateBoundary
              state="error"
              title="Gagal memuat /api/v1/layers"
              onRetry={onRetry}
            />
          </div>
        ) : groups.length === 0 ? (
          <div className="p-2">
            <DataStateBoundary
              state="empty"
              title="Belum ada grup layer terdaftar"
              description="Jalankan impor data katalog untuk menampilkan layer peta Karawang."
            />
          </div>
        ) : filteredGroups.length === 0 ? (
          <div className="px-3 py-6 text-center text-xs text-muted-foreground">
            <p>Tidak ada layer yang cocok.</p>
            <button
              type="button"
              onClick={() => {
                setFilterQuery("");
                setOnlyActive(false);
              }}
              className="mt-1.5 text-[11px] font-medium text-primary hover:underline"
            >
              Tampilkan semua layer
            </button>
          </div>
        ) : (
          <div className="space-y-0.5">
            {filteredGroups.map(({ group, allInGroup, matched }) => {
              const expanded = isGroupExpanded(group.code);
              const groupActiveCount = allInGroup.filter((l) =>
                Boolean(visibleLayers[l.slug]),
              ).length;
              const groupAvailableCount = allInGroup.filter(
                (l) => l.status === "available" || l.status === "stale",
              ).length;

              return (
                <section key={group.code} className="py-0.5">
                  {/* Group Tree Node */}
                  <button
                    type="button"
                    onClick={() => toggleGroup(group.code)}
                    className="group/sec flex h-7 w-full items-center justify-between gap-1.5 rounded-md px-2 text-left transition-colors hover:bg-surface/80"
                    aria-expanded={expanded}
                  >
                    <span className="flex min-w-0 items-center gap-1.5">
                      <ChevronRight
                        className={cn(
                          "h-3 w-3 shrink-0 text-muted-foreground/75 transition-transform duration-150 group-hover/sec:text-foreground",
                          expanded && "rotate-90",
                        )}
                        aria-hidden="true"
                      />
                      <span
                        className={cn(
                          "truncate text-[11px] font-semibold tracking-tight transition-colors",
                          groupActiveCount > 0
                            ? "text-foreground"
                            : "text-muted-foreground group-hover/sec:text-foreground",
                        )}
                      >
                        {group.label}
                      </span>
                    </span>

                    <span className="flex shrink-0 items-center gap-1.5 text-[10px] tabular-nums">
                      {groupActiveCount > 0 ? (
                        <span
                          className="inline-flex items-center gap-1 font-semibold text-primary"
                          title={`${groupActiveCount} layer aktif pada grup ini`}
                        >
                          <span
                            className="h-1.5 w-1.5 rounded-full bg-primary"
                            aria-hidden="true"
                          />
                          {groupActiveCount}
                        </span>
                      ) : (
                        <span
                          className="text-muted-foreground/65"
                          title={`${groupAvailableCount} dari ${allInGroup.length} layer tersedia`}
                        >
                          {groupAvailableCount}/{allInGroup.length}
                        </span>
                      )}
                    </span>
                  </button>

                  {/* Indented Child Tree with Vertical Guide Line */}
                  {expanded && (
                    <div className="ml-[13px] mt-0.5 space-y-0.5 border-l border-border/65 pl-2">
                      {matched.map((layer) => {
                        const canToggle = layer.status === "available" || layer.status === "stale";
                        const isVisible = Boolean(visibleLayers[layer.slug]);
                        const opacity = layerOpacities[layer.slug] ?? layer.default_opacity;
                        const isMetadataSelected =
                          selectedLayerSlug === layer.slug &&
                          rightPanelOpen &&
                          rightPanelTab === "metadata";

                        return (
                          <div
                            key={layer.slug}
                            className={cn(
                              "group relative rounded-md px-2 py-1.5 transition-colors duration-100",
                              isVisible
                                ? "bg-primary/[0.055] hover:bg-primary/[0.085]"
                                : canToggle
                                  ? "hover:bg-surface/85"
                                  : "opacity-60",
                              isMetadataSelected && "ring-1 ring-inset ring-primary/30",
                            )}
                          >
                            <div className="flex items-start gap-1.5">
                              {/* Clickable label toggles layer visibility (Fitts's Law & checkbox mental model) */}
                              <label
                                className={cn(
                                  "flex min-w-0 flex-1 items-start gap-2",
                                  canToggle ? "cursor-pointer" : "cursor-not-allowed",
                                )}
                                title={
                                  canToggle
                                    ? `${layer.name} — klik untuk ${isVisible ? "menyembunyikan" : "menampilkan"}`
                                    : (layer.unavailable_reason ?? "Data belum tersedia")
                                }
                              >
                                <input
                                  type="checkbox"
                                  checked={isVisible}
                                  disabled={!canToggle}
                                  onChange={() => toggleLayer(layer.slug)}
                                  aria-label={`Tampilkan layer ${layer.name}`}
                                  className="mt-[3px] h-3.5 w-3.5 shrink-0 rounded border-input accent-primary disabled:cursor-not-allowed disabled:opacity-45"
                                />

                                <LayerSwatch layer={layer} active={isVisible} />

                                <span
                                  className={cn(
                                    "min-w-0 flex-1 text-xs leading-[1.35] transition-colors",
                                    isVisible
                                      ? "font-medium text-foreground"
                                      : canToggle
                                        ? "font-normal text-foreground/80 group-hover:text-foreground"
                                        : "font-normal text-muted-foreground",
                                  )}
                                >
                                  {layer.name}
                                </span>
                              </label>

                              {/* Dedicated metadata inspector trigger */}
                              <button
                                type="button"
                                onClick={() => selectLayer(layer.slug)}
                                className={cn(
                                  "-mr-0.5 -mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded text-muted-foreground transition-all hover:bg-background hover:text-foreground focus-visible:opacity-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/35",
                                  isMetadataSelected
                                    ? "bg-primary/10 text-primary opacity-100"
                                    : "opacity-35 group-hover:opacity-100",
                                )}
                                aria-label={`Lihat metadata ${layer.name}`}
                                title="Lihat metadata, sumber & keterbatasan"
                              >
                                <Info className="h-3 w-3" />
                              </button>
                            </div>

                            {/* Exceptional status indicators only (never renders redundant green "Tersedia") */}
                            {layer.is_demo && (
                              <div className="mt-1 pl-5">
                                <StatusBadge
                                  status="demo"
                                  domain="dataset"
                                  labelOverride="DEMO DATA"
                                  className="px-1.5 py-0 text-[10px]"
                                />
                              </div>
                            )}

                            {!canToggle && (
                              <div className="mt-0.5 pl-5 text-[10px] text-muted-foreground">
                                Belum tersedia
                              </div>
                            )}

                            {layer.status === "stale" && (
                              <div className="mt-0.5 flex items-center gap-1 pl-5 text-[10px] text-amber-600">
                                <Clock className="h-2.5 w-2.5 shrink-0" aria-hidden="true" />
                                <span>Perlu pembaruan</span>
                              </div>
                            )}

                            {layer.status === "failed" && (
                              <div className="mt-0.5 flex items-center gap-1 pl-5 text-[10px] text-danger">
                                <XCircle className="h-2.5 w-2.5 shrink-0" aria-hidden="true" />
                                <span>Gagal dimuat</span>
                              </div>
                            )}

                            {/* Progressive disclosure: provenance, sub-filters & opacity appear cleanly when layer is active */}
                            {canToggle && isVisible && (
                              <div className="mt-1.5 space-y-2 pl-5">
                                {!layer.is_demo && (
                                  <DataOriginBadge
                                    origin={layer.data_origin}
                                    prototypeSource={layer.prototype_source}
                                    variant="quiet"
                                    className="text-[10px]"
                                  />
                                )}

                                {layer.slug === CRITICAL_FACILITIES_LAYER_SLUG &&
                                  (() => {
                                    const allCategoriesOn = FACILITY_CATEGORIES.every(
                                      (c) => facilityCategories[c.id],
                                    );
                                    return (
                                      <div
                                        className="space-y-1.5 rounded-md bg-background/85 p-1.5 ring-1 ring-inset ring-border/65"
                                        aria-label="Filter kategori fasilitas penting"
                                      >
                                        <div className="flex items-center justify-between px-0.5">
                                          <span className="text-[10px] font-medium text-muted-foreground">
                                            Kategori
                                          </span>
                                          <button
                                            type="button"
                                            onClick={() =>
                                              setAllFacilityCategories(!allCategoriesOn)
                                            }
                                            className="text-[10px] font-medium text-primary hover:underline"
                                          >
                                            {allCategoriesOn ? "Prioritas" : "Semua"}
                                          </button>
                                        </div>

                                        <div className="grid grid-cols-2 gap-1">
                                          {FACILITY_CATEGORIES.map((cat) => {
                                            const enabled = facilityCategories[cat.id];
                                            return (
                                              <button
                                                key={cat.id}
                                                type="button"
                                                aria-pressed={enabled}
                                                onClick={() => toggleFacilityCategory(cat.id)}
                                                title={`${enabled ? "Sembunyikan" : "Tampilkan"} ${cat.legendLabel}`}
                                                className={cn(
                                                  "flex items-center gap-1.5 rounded px-1.5 py-1 text-left text-[10px] leading-tight transition-all",
                                                  enabled
                                                    ? "bg-primary/[0.07] font-medium text-foreground ring-1 ring-inset ring-primary/25"
                                                    : "bg-surface/70 text-muted-foreground opacity-65 hover:opacity-100",
                                                )}
                                              >
                                                <span
                                                  aria-hidden="true"
                                                  className={cn(
                                                    "h-2 w-2 shrink-0 rounded-full ring-1 ring-black/10",
                                                    !enabled && "opacity-45",
                                                  )}
                                                  style={{ backgroundColor: cat.color }}
                                                />
                                                <span className="truncate">{cat.label}</span>
                                              </button>
                                            );
                                          })}
                                        </div>

                                        <button
                                          type="button"
                                          role="switch"
                                          aria-checked={facilityWithinRegionOnly}
                                          onClick={() =>
                                            setFacilityWithinRegionOnly(!facilityWithinRegionOnly)
                                          }
                                          className="flex w-full items-center justify-between gap-1.5 rounded px-1 py-0.5 text-left text-[10px] text-muted-foreground transition-colors hover:bg-surface hover:text-foreground"
                                          title="Sembunyikan titik fasilitas dari area penyangga di luar batas Kabupaten Karawang"
                                        >
                                          <span className="truncate">Hanya dalam Karawang</span>
                                          <span
                                            aria-hidden="true"
                                            className={cn(
                                              "inline-flex h-3.5 w-6 shrink-0 items-center rounded-full p-0.5 transition-colors",
                                              facilityWithinRegionOnly
                                                ? "bg-primary justify-end"
                                                : "bg-border justify-start",
                                            )}
                                          >
                                            <span className="h-2.5 w-2.5 rounded-full bg-white shadow-2xs" />
                                          </span>
                                        </button>
                                      </div>
                                    );
                                  })()}

                                <div className="flex items-center gap-2">
                                  <label
                                    htmlFor={`opacity-${layer.slug}`}
                                    className="shrink-0 text-[10px] text-muted-foreground"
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
                                    className="h-1 min-w-0 flex-1 cursor-pointer accent-primary"
                                  />
                                  <span className="w-7 shrink-0 text-right text-[10px] font-medium text-foreground/75 tabular-nums">
                                    {Math.round(opacity * 100)}%
                                  </span>
                                </div>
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
