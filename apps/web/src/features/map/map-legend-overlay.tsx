"use client";

import { useState } from "react";
import { Building2, ChevronDown, ChevronUp } from "lucide-react";

import {
  CRITICAL_FACILITIES_LAYER_SLUG,
  FACILITY_CATEGORIES,
} from "@/features/map/facility-filters";
import {
  BASEMAP_BUILDINGS_DEFAULT_HEIGHT_M,
  OPEN_BUILDINGS_DEFAULT_HEIGHT_M,
  OPEN_BUILDINGS_LAYER_SLUG,
} from "@/features/map/terrain-3d";
import type { MapLayer, RegionCurrent } from "@/lib/api/types";
import { useMapStore } from "@/stores/map-store";

interface MapLegendOverlayProps {
  layers: MapLayer[];
  region: RegionCurrent | undefined;
}

export function MapLegendOverlay({ layers, region }: MapLegendOverlayProps) {
  const [expanded, setExpanded] = useState(true);
  const visibleLayers = useMapStore((s) => s.visibleLayers);
  const is3dMode = useMapStore((s) => s.is3dMode);
  const show3dBuildings = useMapStore((s) => s.show3dBuildings);
  const basemapId = useMapStore((s) => s.basemapId);
  const facilityCategories = useMapStore((s) => s.facilityCategories);
  const facilityWithinRegionOnly = useMapStore((s) => s.facilityWithinRegionOnly);
  const activeLayers = layers.filter((layer) => Boolean(visibleLayers[layer.slug]));
  const openBuildingsVisible = Boolean(visibleLayers[OPEN_BUILDINGS_LAYER_SLUG]);
  const basemap3dBuildingsVisible = is3dMode && show3dBuildings && basemapId !== "osm-raster";

  // When no layers are active, render a single unobtrusive pill instead of a bulky legend card.
  if (activeLayers.length === 0) {
    return (
      <div className="pointer-events-auto inline-flex items-center gap-2 rounded-md border border-border/90 bg-background/90 px-2.5 py-1 text-[11px] text-muted-foreground shadow-xs backdrop-blur-sm">
        {region?.default_view.is_approximate !== false && (
          <>
            <span className="inline-flex items-center gap-1.5 text-foreground">
              <span className="inline-block h-2 w-3.5 shrink-0 rounded-xs border border-dashed border-primary bg-primary/10" />
              <span>Bbox perkiraan Karawang</span>
            </span>
            <span aria-hidden="true">·</span>
          </>
        )}
        <span>Belum ada layer aktif</span>
      </div>
    );
  }

  return (
    <div className="pointer-events-auto w-60 rounded-lg border border-border/90 bg-background/95 text-xs shadow-sm backdrop-blur-sm">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        className="flex w-full items-center justify-between px-3 py-2 text-left text-xs font-semibold text-foreground"
        aria-expanded={expanded}
      >
        <span className="tabular-nums">Legenda ({activeLayers.length})</span>
        {expanded ? (
          <ChevronDown className="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />
        ) : (
          <ChevronUp className="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />
        )}
      </button>

      {expanded && (
        <div className="thin-scrollbar max-h-60 space-y-2.5 overflow-y-auto border-t border-border/70 px-3 py-2">
          {activeLayers.map((layer) => {
            const isFacilities = layer.slug === CRITICAL_FACILITIES_LAYER_SLUG;
            const isAdminBoundaries = layer.slug === "karawang-admin-boundaries";
            const legendItems = isFacilities
              ? FACILITY_CATEGORIES.filter((cat) => facilityCategories[cat.id]).map((cat) => ({
                  label: cat.legendLabel,
                  color: cat.color,
                  swatch: "point" as const,
                }))
              : layer.legend.items.map((item) =>
                  isAdminBoundaries && item.label.includes("Desa")
                    ? { ...item, label: `${item.label} · Z ≥ 10` }
                    : item,
                );

            return (
              <div key={layer.slug} className="space-y-1">
                <div className="flex items-baseline justify-between gap-1 text-[11px] font-medium text-foreground">
                  <span>
                    {layer.legend.title}
                    {layer.legend.unit ? ` (${layer.legend.unit})` : ""}
                  </span>
                  {isFacilities && facilityWithinRegionOnly && (
                    <span className="text-[9.5px] font-normal text-muted-foreground">Karawang</span>
                  )}
                </div>
                {legendItems.length === 0 ? (
                  <p className="text-[10.5px] italic text-muted-foreground">
                    Tidak ada kategori fasilitas dipilih
                  </p>
                ) : (
                  <ul className="space-y-1">
                    {legendItems.map((item) => (
                      <li
                        key={item.label}
                        className="flex items-center gap-2 text-[11px] text-muted-foreground"
                      >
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
                        <span className="truncate text-foreground">{item.label}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            );
          })}

          {is3dMode && (openBuildingsVisible || basemap3dBuildingsVisible) && (
            <div className="space-y-1 border-t border-border/70 pt-2 text-[10px] leading-snug text-muted-foreground">
              <div className="inline-flex items-center gap-1 font-semibold text-foreground">
                <Building2 className="h-3 w-3 text-primary" aria-hidden="true" />
                <span>Tinggi Bangunan 3D (Default)</span>
              </div>
              {openBuildingsVisible && (
                <p>
                  Open Buildings (Z ≥ 13): ekstrusi default{" "}
                  <strong className="text-foreground tabular-nums">
                    {OPEN_BUILDINGS_DEFAULT_HEIGHT_M.toString().replace(".", ",")} m
                  </strong>{" "}
                  indikatif (bukan pengukuran LiDAR).
                </p>
              )}
              {basemap3dBuildingsVisible && (
                <p>
                  Basemap OSM (Z ≥ 14,5): tinggi default{" "}
                  <strong className="text-foreground tabular-nums">
                    {BASEMAP_BUILDINGS_DEFAULT_HEIGHT_M} m
                  </strong>{" "}
                  bila tanpa tag tinggi di OSM
                  {openBuildingsVisible ? " (diredupkan agar layer titik rawan menonjol)." : "."}
                </p>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
