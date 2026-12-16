"use client";

import { useMapStore } from "@/stores/map-store";
import type { MapLayer, RegionCurrent } from "@/lib/api/types";

interface MapLegendOverlayProps {
  layers: MapLayer[];
  region: RegionCurrent | undefined;
}

export function MapLegendOverlay({ layers, region }: MapLegendOverlayProps) {
  const visibleLayers = useMapStore((s) => s.visibleLayers);
  const activeLayers = layers.filter((layer) => Boolean(visibleLayers[layer.slug]));

  return (
    <div className="pointer-events-auto absolute bottom-3 left-3 z-10 max-w-xs rounded-lg border border-border bg-background/95 p-2.5 text-xs shadow-sm backdrop-blur-sm">
      <div className="mb-1.5 font-semibold text-foreground">Legenda Peta</div>

      {activeLayers.length === 0 ? (
        <div className="space-y-1.5 text-[11px] text-muted-foreground">
          {region?.default_view.is_approximate !== false && (
            <div className="flex items-center gap-2 text-foreground">
              <span className="inline-block h-2.5 w-4 shrink-0 rounded-xs border-2 border-dashed border-primary bg-primary/10" />
              <span>Bbox perkiraan Kabupaten Karawang (sementara)</span>
            </div>
          )}
          <p className="leading-snug">
            Belum ada layer aktif. Klik ikon info pada daftar layer di kiri untuk meninjau pratinjau
            legenda &amp; metadata.
          </p>
        </div>
      ) : (
        <div className="max-h-48 space-y-2.5 overflow-y-auto pr-1">
          {activeLayers.map((layer) => (
            <div key={layer.slug} className="space-y-1">
              <div className="text-[11px] font-medium text-foreground">
                {layer.legend.title}
                {layer.legend.unit ? ` (${layer.legend.unit})` : ""}
              </div>
              <ul className="space-y-1">
                {layer.legend.items.map((item) => (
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
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
