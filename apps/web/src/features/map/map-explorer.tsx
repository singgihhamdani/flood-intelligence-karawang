"use client";

import dynamic from "next/dynamic";
import { useEffect, useRef, useState } from "react";
import { Loader2 } from "lucide-react";

import { HistoricalReplayDock } from "@/features/map/historical-replay-dock";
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
  const [cursorInfo, setCursorInfo] = useState<{ lon: number; lat: number; zoom: number } | null>(
    null,
  );
  const deepLinkAppliedRef = useRef(false);

  const leftPanelOpen = useMapStore((s) => s.leftPanelOpen);
  const rightPanelOpen = useMapStore((s) => s.rightPanelOpen);
  const syncFromRegistry = useMapStore((s) => s.syncFromRegistry);
  const toggleLayer = useMapStore((s) => s.toggleLayer);
  const set3dMode = useMapStore((s) => s.set3dMode);
  const requestView = useMapStore((s) => s.requestView);
  const setPendingFocusTarget = useMapStore((s) => s.setPendingFocusTarget);

  useEffect(() => {
    if (registry?.layers) {
      syncFromRegistry(registry.layers);
    }
  }, [registry, syncFromRegistry]);

  // Honor deep-link parameters (?bbox=...&mode=3d&layers=...&focusLayer=...&focusId=...)
  useEffect(() => {
    if (deepLinkAppliedRef.current || !registry?.layers || typeof window === "undefined") {
      return;
    }
    const params = new URLSearchParams(window.location.search);
    const bboxParam = params.get("bbox");
    const modeParam = params.get("mode");
    const layersParam = params.get("layers");
    const focusLayerParam = params.get("focusLayer");
    const focusIdParam = params.get("focusId");
    if (!bboxParam && !modeParam && !layersParam && !(focusLayerParam && focusIdParam)) {
      return;
    }
    deepLinkAppliedRef.current = true;

    if (layersParam) {
      for (const slug of layersParam
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean)) {
        toggleLayer(slug, true);
      }
    }

    if (focusLayerParam && focusIdParam) {
      toggleLayer(focusLayerParam, true);
      setPendingFocusTarget({
        layerSlug: focusLayerParam,
        featureId: focusIdParam,
      });
    }

    const want3d = modeParam === "3d";
    if (want3d) {
      set3dMode(true);
    }
    const effective3d = useMapStore.getState().is3dMode;

    if (bboxParam) {
      const nums = bboxParam.split(",").map(Number);
      if (nums.length === 4 && nums.every((n) => Number.isFinite(n))) {
        const [minLon, minLat, maxLon, maxLat] = nums as [number, number, number, number];
        // Add small padding so single hotspots aren't overly tight.
        const padLon = Math.max(0.004, (maxLon - minLon) * 0.35);
        const padLat = Math.max(0.004, (maxLat - minLat) * 0.35);
        requestView({
          bbox: [minLon - padLon, minLat - padLat, maxLon + padLon, maxLat + padLat],
          pitch: effective3d ? 54 : 0,
          bearing: effective3d ? -18 : 0,
          label: "Fokus wilayah terpilih",
        });
      }
    }
  }, [registry, toggleLayer, set3dMode, requestView, setPendingFocusTarget]);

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
        <MapCanvas region={region} layers={layers} onCursorChange={setCursorInfo} />

        {/* Single stacked bottom-left zone: coordinates + legend chip never collide with bottom-right controls */}
        <div className="pointer-events-none absolute bottom-3 left-3 z-10 flex flex-col items-start gap-1.5">
          {cursorInfo && (
            <div className="hidden rounded-md border border-border/90 bg-background/90 px-2 py-0.5 text-[10px] text-muted-foreground shadow-xs backdrop-blur-sm sm:block">
              <span className="tabular-nums">
                {cursorInfo.lat.toFixed(5)}°, {cursorInfo.lon.toFixed(5)}° · Z{" "}
                {cursorInfo.zoom.toFixed(1)}
              </span>
            </div>
          )}
          <MapLegendOverlay layers={layers} region={region} />
        </div>

        <HistoricalReplayDock />
      </div>

      {rightPanelOpen && <RightInspectorPanel layers={layers} />}
    </div>
  );
}
