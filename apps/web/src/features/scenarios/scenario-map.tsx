"use client";

import { useEffect, useRef, useState } from "react";
import {
  AttributionControl,
  Map as MapLibreMap,
  Marker,
  NavigationControl,
  ScaleControl,
  setWorkerUrl,
  type GeoJSONSource,
  type MapMouseEvent,
} from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";

import { getBasemapOption } from "@/features/map/basemaps";
import {
  DEFAULT_KARAWANG_BBOX,
  assessWebGl3dCapability,
  prefersReducedMotion,
  sync3dBasemapBuildings,
  sync3dTerrainAndHillshade,
} from "@/features/map/terrain-3d";
import type { ScenarioDisplayVariable } from "@/features/scenarios/scenario-helpers";

const SCENARIO_RASTER_SOURCE_ID = "fip-scenario-raster-src";
const SCENARIO_RASTER_LAYER_ID = "fip-scenario-raster-layer";
const ADMIN_VILLAGES_SOURCE_ID = "fip-scenario-villages-src";
const ADMIN_VILLAGES_LINE_ID = "fip-scenario-villages-line";
const ADMIN_SELECTED_FILL_ID = "fip-scenario-selected-village-fill";
const ADMIN_SELECTED_LINE_ID = "fip-scenario-selected-village-line";
const RIVERS_SOURCE_ID = "fip-scenario-rivers-src";
const RIVERS_LINE_ID = "fip-scenario-rivers-line";

type GeoJsonFeatureCollection = {
  type: "FeatureCollection";
  features: Array<{
    id?: string | number;
    type: "Feature";
    properties?: Record<string, unknown>;
    geometry?: {
      type: string;
      coordinates?: unknown;
    };
  }>;
};

function computeFeatureBbox(geom: { type: string; coordinates?: unknown } | undefined): [number, number, number, number] | null {
  if (!geom || !geom.coordinates) {
    return null;
  }
  let minLon = Infinity;
  let minLat = Infinity;
  let maxLon = -Infinity;
  let maxLat = -Infinity;

  const visit = (node: unknown) => {
    if (!Array.isArray(node)) {
      return;
    }
    if (
      node.length >= 2 &&
      typeof node[0] === "number" &&
      typeof node[1] === "number" &&
      Number.isFinite(node[0]) &&
      Number.isFinite(node[1])
    ) {
      minLon = Math.min(minLon, node[0]);
      maxLon = Math.max(maxLon, node[0]);
      minLat = Math.min(minLat, node[1]);
      maxLat = Math.max(maxLat, node[1]);
      return;
    }
    for (const child of node) {
      visit(child);
    }
  };
  visit(geom.coordinates);

  if (!Number.isFinite(minLon)) {
    return null;
  }
  return [minLon, minLat, maxLon, maxLat];
}

export interface ScenarioMapProps {
  tileUrl: string | null;
  effectiveVariable: ScenarioDisplayVariable;
  opacity: number;
  bbox: [number, number, number, number] | null;
  terrainTileUrl: string | null;
  is3dMode: boolean;
  on3dFallback?: (reason: string) => void;
  selectedPoint: { lon: number; lat: number } | null;
  onSelectPoint: (pt: { lon: number; lat: number }) => void;
  selectedVillageId: string | null;
  resetCounter: number;
}

export function ScenarioMap({
  tileUrl,
  effectiveVariable,
  opacity,
  bbox,
  terrainTileUrl,
  is3dMode,
  on3dFallback,
  selectedPoint,
  onSelectPoint,
  selectedVillageId,
  resetCounter,
}: ScenarioMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const markerRef = useRef<Marker | null>(null);
  const villagesCacheRef = useRef<GeoJsonFeatureCollection | null>(null);
  const [styleReady, setStyleReady] = useState(false);
  const [webglError, setWebglError] = useState<string | null>(null);

  const onSelectPointRef = useRef(onSelectPoint);
  useEffect(() => {
    onSelectPointRef.current = onSelectPoint;
  }, [onSelectPoint]);

  const on3dFallbackRef = useRef(on3dFallback);
  useEffect(() => {
    on3dFallbackRef.current = on3dFallback;
  }, [on3dFallback]);

  // Initialize MapLibre map once
  useEffect(() => {
    const container = containerRef.current;
    if (!container || mapRef.current) {
      return;
    }

    setWorkerUrl("/maplibre-gl-worker.mjs");
    const targetBbox = bbox ?? DEFAULT_KARAWANG_BBOX;
    const basemap = getBasemapOption("openfreemap-positron");

    let map: MapLibreMap;
    try {
      map = new MapLibreMap({
        container,
        style: basemap.style,
        bounds: [
          [targetBbox[0], targetBbox[1]],
          [targetBbox[2], targetBbox[3]],
        ],
        fitBoundsOptions: {
          padding: { top: 44, bottom: 44, left: 36, right: 36 },
        },
        maxPitch: 68,
        attributionControl: false,
      });
    } catch (err) {
      const msg =
        err instanceof Error
          ? err.message
          : "WebGL tidak tersedia untuk merender peta skenario.";
      queueMicrotask(() => setWebglError(msg));
      return;
    }

    map.addControl(new AttributionControl({ compact: true }), "bottom-right");
    map.addControl(new ScaleControl({ maxWidth: 110, unit: "metric" }), "bottom-right");
    map.addControl(new NavigationControl({ visualizePitch: true }), "top-right");

    const onStyleLoad = () => {
      setStyleReady(true);

      // Load subtle administrative village boundaries & official major rivers for spatial context
      void fetch("/api/v1/areas?level=village&format=geojson&limit=500")
        .then((res) => (res.ok ? res.json() : null))
        .then((fc: GeoJsonFeatureCollection | null) => {
          if (!fc || fc.type !== "FeatureCollection" || !mapRef.current) {
            return;
          }
          villagesCacheRef.current = fc;
          const m = mapRef.current;
          if (!m.getSource(ADMIN_VILLAGES_SOURCE_ID)) {
            m.addSource(ADMIN_VILLAGES_SOURCE_ID, { type: "geojson", data: fc as never });
          } else {
            (m.getSource(ADMIN_VILLAGES_SOURCE_ID) as GeoJSONSource).setData(fc as never);
          }
          if (!m.getLayer(ADMIN_VILLAGES_LINE_ID)) {
            m.addLayer({
              id: ADMIN_VILLAGES_LINE_ID,
              type: "line",
              source: ADMIN_VILLAGES_SOURCE_ID,
              paint: {
                "line-color": "#475569",
                "line-width": ["interpolate", ["linear"], ["zoom"], 9, 0.45, 13, 1.1],
                "line-opacity": 0.45,
              },
            });
          }
          if (!m.getLayer(ADMIN_SELECTED_FILL_ID)) {
            m.addLayer({
              id: ADMIN_SELECTED_FILL_ID,
              type: "fill",
              source: ADMIN_VILLAGES_SOURCE_ID,
              filter: ["==", ["get", "id"], ""],
              paint: {
                "fill-color": "#1D4ED8",
                "fill-opacity": 0.14,
              },
            });
          }
          if (!m.getLayer(ADMIN_SELECTED_LINE_ID)) {
            m.addLayer({
              id: ADMIN_SELECTED_LINE_ID,
              type: "line",
              source: ADMIN_VILLAGES_SOURCE_ID,
              filter: ["==", ["get", "id"], ""],
              paint: {
                "line-color": "#1D4ED8",
                "line-width": 2.4,
              },
            });
          }
        })
        .catch(() => {});

      void fetch("/api/v1/rivers?river_class=river&format=geojson")
        .then((res) => (res.ok ? res.json() : null))
        .then((fc: GeoJsonFeatureCollection | null) => {
          if (!fc || fc.type !== "FeatureCollection" || !mapRef.current) {
            return;
          }
          const m = mapRef.current;
          if (!m.getSource(RIVERS_SOURCE_ID)) {
            m.addSource(RIVERS_SOURCE_ID, { type: "geojson", data: fc as never });
          }
          if (!m.getLayer(RIVERS_LINE_ID)) {
            m.addLayer({
              id: RIVERS_LINE_ID,
              type: "line",
              source: RIVERS_SOURCE_ID,
              paint: {
                "line-color": "#0284C7",
                "line-width": ["interpolate", ["linear"], ["zoom"], 9, 1.1, 13, 2.2],
                "line-opacity": 0.72,
              },
            });
          }
        })
        .catch(() => {});
    };

    const onClick = (event: MapMouseEvent) => {
      onSelectPointRef.current({
        lon: Number(event.lngLat.lng.toFixed(6)),
        lat: Number(event.lngLat.lat.toFixed(6)),
      });
    };

    map.on("style.load", onStyleLoad);
    map.on("click", onClick);
    map.getCanvas().style.cursor = "crosshair";

    mapRef.current = map;

    return () => {
      markerRef.current?.remove();
      markerRef.current = null;
      map.remove();
      mapRef.current = null;
      setStyleReady(false);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Sync live TiTiler Float32 COG flood depth / velocity overlay
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !styleReady) {
      return;
    }

    if (map.getLayer(SCENARIO_RASTER_LAYER_ID)) {
      map.removeLayer(SCENARIO_RASTER_LAYER_ID);
    }
    if (map.getSource(SCENARIO_RASTER_SOURCE_ID)) {
      map.removeSource(SCENARIO_RASTER_SOURCE_ID);
    }

    if (!tileUrl) {
      return;
    }

    const absUrl = tileUrl.startsWith("http")
      ? tileUrl
      : `${window.location.origin}${tileUrl}`;

    map.addSource(SCENARIO_RASTER_SOURCE_ID, {
      type: "raster",
      tiles: [absUrl],
      tileSize: 256,
      minzoom: 6,
      maxzoom: 16,
    });

    const beforeLayer = map.getLayer(ADMIN_VILLAGES_LINE_ID)
      ? ADMIN_VILLAGES_LINE_ID
      : undefined;

    map.addLayer(
      {
        id: SCENARIO_RASTER_LAYER_ID,
        type: "raster",
        source: SCENARIO_RASTER_SOURCE_ID,
        paint: {
          "raster-opacity": opacity,
          "raster-resampling": "nearest",
          "raster-fade-duration": 80,
        },
      },
      beforeLayer,
    );
  }, [tileUrl, styleReady]);

  // Smooth opacity updates without recreating source
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !styleReady || !map.getLayer(SCENARIO_RASTER_LAYER_ID)) {
      return;
    }
    map.setPaintProperty(SCENARIO_RASTER_LAYER_ID, "raster-opacity", opacity);
  }, [opacity, styleReady]);

  // Sync 2D vs 3D FABDEM Terrarium terrain mode
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !styleReady) {
      return;
    }

    const reduced = prefersReducedMotion();
    if (is3dMode) {
      const cap = assessWebGl3dCapability();
      if (!cap.supported) {
        on3dFallbackRef.current?.(
          cap.reason ?? "Perangkat tidak mendukung akselerasi WebGL 3D.",
        );
        return;
      }
      sync3dTerrainAndHillshade(map, {
        is3dMode: true,
        terrainExaggeration: 3.5,
        terrainTileUrl: terrainTileUrl
          ? terrainTileUrl.startsWith("http")
            ? terrainTileUrl
            : `${window.location.origin}${terrainTileUrl}`
          : null,
        staticHillshadeActive: false,
      });
      sync3dBasemapBuildings(map, {
        is3dMode: true,
        show3dBuildings: true,
        thematicBuildingsActive: false,
      });
      map.easeTo({ pitch: 52, bearing: -14, duration: reduced ? 0 : 650 });
    } else {
      sync3dTerrainAndHillshade(map, {
        is3dMode: false,
        terrainExaggeration: 1,
        terrainTileUrl: null,
        staticHillshadeActive: false,
      });
      sync3dBasemapBuildings(map, {
        is3dMode: false,
        show3dBuildings: false,
        thematicBuildingsActive: false,
      });
      map.easeTo({ pitch: 0, bearing: 0, duration: reduced ? 0 : 450 });
    }
  }, [is3dMode, terrainTileUrl, styleReady]);

  // Sync inspected point marker pin
  useEffect(() => {
    const map = mapRef.current;
    if (!map) {
      return;
    }
    if (!selectedPoint) {
      markerRef.current?.remove();
      markerRef.current = null;
      return;
    }
    if (!markerRef.current) {
      markerRef.current = new Marker({ color: "#1D4ED8" })
        .setLngLat([selectedPoint.lon, selectedPoint.lat])
        .addTo(map);
    } else {
      markerRef.current.setLngLat([selectedPoint.lon, selectedPoint.lat]);
    }
  }, [selectedPoint]);

  // Highlight & fly to selected village from table
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !styleReady) {
      return;
    }
    const targetId = selectedVillageId ?? "";
    if (map.getLayer(ADMIN_SELECTED_FILL_ID)) {
      map.setFilter(ADMIN_SELECTED_FILL_ID, ["==", ["get", "id"], targetId]);
    }
    if (map.getLayer(ADMIN_SELECTED_LINE_ID)) {
      map.setFilter(ADMIN_SELECTED_LINE_ID, ["==", ["get", "id"], targetId]);
    }

    if (!selectedVillageId || !villagesCacheRef.current) {
      return;
    }
    const feat = villagesCacheRef.current.features.find(
      (f) => String(f.properties?.id ?? f.id ?? "") === selectedVillageId,
    );
    const vBbox = computeFeatureBbox(feat?.geometry);
    if (vBbox) {
      const reduced = prefersReducedMotion();
      map.fitBounds(
        [
          [vBbox[0], vBbox[1]],
          [vBbox[2], vBbox[3]],
        ],
        {
          padding: { top: 56, bottom: 56, left: 48, right: 48 },
          maxZoom: 13.5,
          duration: reduced ? 0 : 650,
        },
      );
    }
  }, [selectedVillageId, styleReady]);

  // Reset extent when requested
  useEffect(() => {
    if (resetCounter === 0) {
      return;
    }
    const map = mapRef.current;
    if (!map) {
      return;
    }
    const targetBbox = bbox ?? DEFAULT_KARAWANG_BBOX;
    const reduced = prefersReducedMotion();
    map.fitBounds(
      [
        [targetBbox[0], targetBbox[1]],
        [targetBbox[2], targetBbox[3]],
      ],
      {
        padding: { top: 44, bottom: 44, left: 36, right: 36 },
        duration: reduced ? 0 : 600,
      },
    );
  }, [resetCounter, bbox]);

  if (webglError) {
    return (
      <div className="flex h-[460px] w-full items-center justify-center rounded-lg border border-slate-200 bg-slate-100 p-6 text-center lg:h-[560px]">
        <div className="max-w-md space-y-2">
          <p className="text-sm font-semibold text-slate-900">
            Peta WebGL tidak dapat dimuat di browser ini
          </p>
          <p className="text-xs text-slate-600">{webglError}</p>
        </div>
      </div>
    );
  }

  return (
    <div className="relative h-[440px] w-full overflow-hidden rounded-lg border border-slate-200 bg-slate-100 sm:h-[500px] lg:h-[560px]">
      <div ref={containerRef} className="h-full w-full" aria-label="Peta simulasi banjir 2D/3D" />

      {/* Cartographic raster legend anchored bottom-left (cleared above wrapped attribution on mobile) */}
      <div className="pointer-events-none absolute bottom-[72px] left-2.5 z-10 rounded-md border border-slate-200 bg-white/95 px-2.5 py-2 text-xs shadow-sm sm:bottom-3 sm:left-3 sm:px-3">
        <p className="font-semibold text-slate-900">
          {effectiveVariable === "velocity"
            ? "Kecepatan Aliran (m/s)"
            : "Kedalaman Genangan (m)"}
        </p>
        {effectiveVariable === "velocity" ? (
          <div className="mt-1.5 space-y-1">
            <div
              className="h-2.5 w-44 rounded-sm"
              style={{
                background:
                  "linear-gradient(90deg, #0D0887 0%, #7E03A8 35%, #CC4778 65%, #F89540 85%, #F0F921 100%)",
              }}
            />
            <div className="flex justify-between text-[11px] tabular-nums text-slate-600">
              <span>0,05</span>
              <span>0,5</span>
              <span>1,0</span>
              <span>2,0+ m/s</span>
            </div>
          </div>
        ) : (
          <div className="mt-1.5 space-y-1">
            <div
              className="h-2.5 w-44 rounded-sm"
              style={{
                background:
                  "linear-gradient(90deg, #EDF8B1 0%, #7FCDBB 25%, #41B6C4 50%, #1D91C0 75%, #081D58 100%)",
              }}
            />
            <div className="flex justify-between text-[11px] tabular-nums text-slate-600">
              <span>0,05</span>
              <span>0,50</span>
              <span>1,25</span>
              <span>2,50+ m</span>
            </div>
          </div>
        )}
        <p className="mt-1 text-[10px] text-slate-500">
          Klik area tergenang untuk inspeksi h &amp; v
        </p>
      </div>
    </div>
  );
}
