"use client";

import dynamic from "next/dynamic";
import { useEffect } from "react";
import { Loader2 } from "lucide-react";

import { LayerManagerPanel } from "@/features/map/layer-manager-panel";
import { MapLegendOverlay } from "@/features/map/map-legend-overlay";
import { MapToolbar } from "@/features/map/map-toolbar";
import { RightInspectorPanel } from "@/features/map/right-inspector-panel";
import { useCurrentRegion, useLayerRegistry } from "@/lib/api/queries";
import { useMapStore } from "@/stores/map-store";

const MapCanvas = dynamic(() => import("@/features/map/map-canvas"), {
  ssr: false,
  loading: () => (
    <div className="flex h-full w-full items-center justify-center bg-surface text-xs text-muted-foreground">
      <Loader2 className="mr-2 h-4 w-4 animate-spin text-primary" aria-hidden="true" />
      Menyiapkan kanvas peta MapLibre...
    </div>
  ),
});

export function MapExplorer() {
  const { data: region } = useCurrentRegion();
  const { data: registry, isLoading, isError, refetch } = useLayerRegistry();

  const leftPanelOpen = useMapStore((s) => s.leftPanelOpen);
  const rightPanelOpen = useMapStore((s) => s.rightPanelOpen);
  const syncFromRegistry = useMapStore((s) => s.syncFromRegistry);

  useEffect(() => {
    if (registry?.layers) {
      syncFromRegistry(registry.layers);
    }
  }, [registry, syncFromRegistry]);

  const groups = registry?.groups ?? [];
  const layers = registry?.layers ?? [];

  return (
    <div className="flex h-full w-full overflow-hidden">
      {leftPanelOpen && (
        <LayerManagerPanel
          groups={groups}
          layers={layers}
          isLoading={isLoading}
          isError={isError}
          onRetry={() => void refetch()}
        />
      )}

      <div className="relative min-w-0 flex-1 overflow-hidden">
        <MapToolbar region={region} />
        <MapCanvas region={region} layers={layers} />
        <MapLegendOverlay layers={layers} region={region} />
      </div>

      {rightPanelOpen && <RightInspectorPanel layers={layers} />}
    </div>
  );
}
