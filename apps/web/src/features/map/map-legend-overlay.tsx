"use client";

import { useState } from "react";
import { ChevronDown, ChevronUp } from "lucide-react";

import type { MapLayer, RegionCurrent } from "@/lib/api/types";
import { useMapStore } from "@/stores/map-store";

interface MapLegendOverlayProps {
  layers: MapLayer[];
  region: RegionCurrent | undefined;
}

export function MapLegendOverlay({ layers, region }: MapLegendOverlayProps) {
  const [expanded, setExpanded] = useState(true);
  const visibleLayers = useMapStore((s) => s.visibleLayers);
  const activeLayers = layers.filter((layer) => Boolean(visibleLayers[layer.slug]));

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
        <span>Legenda ({activeLayers.length})</span>
        {expanded ? (
          <ChevronDown className="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />
        ) : (
          <ChevronUp className="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />
        )}
      </button>

      {expanded && (
        <div className="max-h-48 space-y-2.5 overflow-y-auto border-t border-border/70 px-3 py-2">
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
