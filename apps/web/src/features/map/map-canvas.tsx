"use client";

import { useEffect, useRef, useState } from "react";
import {
  AttributionControl,
  Map as MapLibreMap,
  NavigationControl,
  ScaleControl,
  setWorkerUrl,
  type GeoJSONSource,
  type MapMouseEvent,
} from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { AlertTriangle } from "lucide-react";

import { getBasemapOption } from "@/features/map/basemaps";
import type { MapLayer, RegionCurrent } from "@/lib/api/types";
import { useMapStore } from "@/stores/map-store";

type GeoJsonPayload = Exclude<Parameters<GeoJSONSource["setData"]>[0], string>;

interface MapCanvasProps {
  region: RegionCurrent | undefined;
  layers: MapLayer[];
}

const APPROX_BBOX_SOURCE_ID = "fip-approx-region-bbox";
const APPROX_BBOX_FILL_ID = "fip-approx-region-bbox-fill";
const APPROX_BBOX_LINE_ID = "fip-approx-region-bbox-line";

function bboxToPolygonFeature(
  bbox: [number, number, number, number],
  label: string,
): GeoJsonPayload {
  const [minLon, minLat, maxLon, maxLat] = bbox;
  return {
    type: "FeatureCollection",
    features: [
      {
        type: "Feature",
        properties: { label },
        geometry: {
          type: "Polygon",
          coordinates: [
            [
              [minLon, minLat],
              [maxLon, minLat],
              [maxLon, maxLat],
              [minLon, maxLat],
              [minLon, minLat],
            ],
          ],
        },
      },
    ],
  };
}

function addApproxBoundaryOverlay(map: MapLibreMap, region: RegionCurrent | undefined) {
  if (!region || !region.default_view.is_approximate) {
    return;
  }
  const fc = bboxToPolygonFeature(region.default_view.bbox, `${region.name} (bbox perkiraan)`);
  if (!map.getSource(APPROX_BBOX_SOURCE_ID)) {
    map.addSource(APPROX_BBOX_SOURCE_ID, { type: "geojson", data: fc });
    map.addLayer({
      id: APPROX_BBOX_FILL_ID,
      type: "fill",
      source: APPROX_BBOX_SOURCE_ID,
      paint: {
        "fill-color": "#2563EB",
        "fill-opacity": 0.04,
      },
    });
    map.addLayer({
      id: APPROX_BBOX_LINE_ID,
      type: "line",
      source: APPROX_BBOX_SOURCE_ID,
      paint: {
        "line-color": "#2563EB",
        "line-width": 2,
        "line-dasharray": [4, 3],
      },
    });
  } else {
    const src = map.getSource(APPROX_BBOX_SOURCE_ID) as GeoJSONSource | undefined;
    src?.setData(fc);
  }
}

export default function MapCanvas({ region, layers }: MapCanvasProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const styleReadyRef = useRef(false);
  const geojsonCacheRef = useRef<Record<string, GeoJsonPayload>>({});
  const lastCommandIdRef = useRef<number>(0);

  const [webglError, setWebglError] = useState<string | null>(null);
  const [cursorInfo, setCursorInfo] = useState<{ lon: number; lat: number; zoom: number } | null>(
    null,
  );
  const [styleRevision, setStyleRevision] = useState(0);

  const basemapId = useMapStore((s) => s.basemapId);
  const visibleLayers = useMapStore((s) => s.visibleLayers);
  const layerOpacities = useMapStore((s) => s.layerOpacities);
  const viewCommand = useMapStore((s) => s.viewCommand);
  const setInspectedFeature = useMapStore((s) => s.setInspectedFeature);

  // Initialize MapLibre once on client mount
  useEffect(() => {
    const container = containerRef.current;
    if (!container || mapRef.current) {
      return;
    }

    // MapLibre v6 resolves ./maplibre-gl-worker.mjs relative to import.meta.url, which breaks
    // under Next.js Turbopack chunks; serve the official ESM worker from /public instead.
    setWorkerUrl("/maplibre-gl-worker.mjs");

    const defaultCenter: [number, number] = region?.default_view.center ?? [107.365, -6.265];
    const defaultZoom = region?.default_view.zoom ?? 10.2;
    const basemap = getBasemapOption(useMapStore.getState().basemapId);

    let map: MapLibreMap;
    try {
      map = new MapLibreMap({
        container,
        style: basemap.style,
        center: defaultCenter,
        zoom: defaultZoom,
        maxPitch: 70,
        attributionControl: false,
      });
    } catch (err) {
      const message =
        err instanceof Error
          ? err.message
          : "WebGL tidak tersedia di browser ini untuk memuat peta MapLibre.";
      queueMicrotask(() => setWebglError(message));
      return;
    }

    map.addControl(new NavigationControl({ visualizePitch: true }), "bottom-right");
    map.addControl(new ScaleControl({ maxWidth: 120, unit: "metric" }), "bottom-right");
    map.addControl(new AttributionControl({ compact: true }), "bottom-right");

    const onStyleLoad = () => {
      styleReadyRef.current = true;
      addApproxBoundaryOverlay(map, region);
      setStyleRevision((rev) => rev + 1);
    };

    const onMouseMove = (event: MapMouseEvent) => {
      setCursorInfo({
        lon: event.lngLat.lng,
        lat: event.lngLat.lat,
        zoom: map.getZoom(),
      });
    };

    map.on("style.load", onStyleLoad);
    map.on("mousemove", onMouseMove);
    map.on("zoomend", () => {
      setCursorInfo((prev) =>
        prev
          ? { ...prev, zoom: map.getZoom() }
          : { lon: defaultCenter[0], lat: defaultCenter[1], zoom: map.getZoom() },
      );
    });

    mapRef.current = map;

    return () => {
      styleReadyRef.current = false;
      map.remove();
      mapRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Keep approximate region overlay synced when region query resolves
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !styleReadyRef.current) {
      return;
    }
    addApproxBoundaryOverlay(map, region);
  }, [region, styleRevision]);

  // Switch basemap style cleanly when user changes basemapId
  const initialBasemapRef = useRef(basemapId);
  useEffect(() => {
    if (initialBasemapRef.current === basemapId) {
      return;
    }
    initialBasemapRef.current = basemapId;
    const map = mapRef.current;
    if (!map) {
      return;
    }
    styleReadyRef.current = false;
    const nextBasemap = getBasemapOption(basemapId);
    map.setStyle(nextBasemap.style);
  }, [basemapId]);

  // Execute camera/extent view commands (Reset View, DAS Citarum, 2D/3D pitch, Ctrl+K)
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !viewCommand || viewCommand.id === lastCommandIdRef.current) {
      return;
    }
    lastCommandIdRef.current = viewCommand.id;

    if (viewCommand.bbox) {
      const [minLon, minLat, maxLon, maxLat] = viewCommand.bbox;
      map.fitBounds(
        [
          [minLon, minLat],
          [maxLon, maxLat],
        ],
        {
          padding: { top: 64, bottom: 48, left: 48, right: 48 },
          duration: 750,
          pitch: viewCommand.pitch,
          bearing: viewCommand.bearing,
        },
      );
      return;
    }

    map.easeTo({
      center: viewCommand.center,
      zoom: viewCommand.zoom,
      pitch: viewCommand.pitch,
      bearing: viewCommand.bearing,
      duration: 600,
    });
  }, [viewCommand]);

  // Sync available GeoJSON layers (e.g. DEMO grid when ALLOW_DEMO_DATA=true, and P2+ vector layers)
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !styleReadyRef.current) {
      return;
    }

    let cancelled = false;

    const syncGeoJsonLayer = async (layer: MapLayer) => {
      if (layer.layer_type !== "geojson" || layer.status !== "available") {
        return;
      }
      const endpoint =
        typeof layer.source_config.endpoint === "string" ? layer.source_config.endpoint : null;
      if (!endpoint) {
        return;
      }

      const sourceId = `fip-src-${layer.slug}`;
      const fillLayerId = `fip-fill-${layer.slug}`;
      const lineLayerId = `fip-line-${layer.slug}`;
      const isVisible = Boolean(visibleLayers[layer.slug]);
      const opacity = layerOpacities[layer.slug] ?? layer.default_opacity;

      if (!isVisible) {
        if (map.getLayer(fillLayerId)) {
          map.setLayoutProperty(fillLayerId, "visibility", "none");
        }
        if (map.getLayer(lineLayerId)) {
          map.setLayoutProperty(lineLayerId, "visibility", "none");
        }
        return;
      }

      let fc = geojsonCacheRef.current[layer.slug];
      if (!fc) {
        try {
          const resp = await fetch(endpoint);
          if (!resp.ok) {
            return;
          }
          fc = (await resp.json()) as GeoJsonPayload;
          if (cancelled) {
            return;
          }
          geojsonCacheRef.current[layer.slug] = fc;
        } catch {
          return;
        }
      }

      if (!mapRef.current || !styleReadyRef.current) {
        return;
      }

      const fillColor =
        typeof layer.style.fillColor === "string" ? layer.style.fillColor : "#2563EB";
      const lineColor =
        typeof layer.style.lineColor === "string" ? layer.style.lineColor : "#1E40AF";

      if (!map.getSource(sourceId)) {
        map.addSource(sourceId, { type: "geojson", data: fc });
      }
      if (!map.getLayer(fillLayerId)) {
        map.addLayer({
          id: fillLayerId,
          type: "fill",
          source: sourceId,
          paint: {
            "fill-color": fillColor,
            "fill-opacity": opacity,
          },
        });
        map.on("click", fillLayerId, (event) => {
          const feature = event.features?.[0];
          if (!feature) {
            return;
          }
          setInspectedFeature({
            layerSlug: layer.slug,
            layerName: layer.name,
            properties: (feature.properties ?? {}) as Record<string, unknown>,
            lngLat: [event.lngLat.lng, event.lngLat.lat],
          });
        });
        map.on("mouseenter", fillLayerId, () => {
          map.getCanvas().style.cursor = "pointer";
        });
        map.on("mouseleave", fillLayerId, () => {
          map.getCanvas().style.cursor = "";
        });
      } else {
        map.setLayoutProperty(fillLayerId, "visibility", "visible");
        map.setPaintProperty(fillLayerId, "fill-opacity", opacity);
      }

      if (!map.getLayer(lineLayerId)) {
        map.addLayer({
          id: lineLayerId,
          type: "line",
          source: sourceId,
          paint: {
            "line-color": lineColor,
            "line-width": 1.5,
            "line-opacity": Math.min(1, opacity + 0.25),
          },
        });
      } else {
        map.setLayoutProperty(lineLayerId, "visibility", "visible");
        map.setPaintProperty(lineLayerId, "line-opacity", Math.min(1, opacity + 0.25));
      }
    };

    for (const layer of layers) {
      void syncGeoJsonLayer(layer);
    }

    return () => {
      cancelled = true;
    };
  }, [layers, visibleLayers, layerOpacities, styleRevision, setInspectedFeature]);

  if (webglError) {
    return (
      <div className="flex h-full w-full items-center justify-center bg-surface p-6">
        <div className="max-w-md space-y-2 rounded-lg border border-warning/40 bg-background p-4 text-sm">
          <div className="flex items-center gap-2 font-semibold text-foreground">
            <AlertTriangle className="h-4 w-4 text-warning" aria-hidden="true" />
            <span>Peta WebGL tidak dapat dimuat</span>
          </div>
          <p className="text-xs text-muted-foreground">{webglError}</p>
        </div>
      </div>
    );
  }

  return (
    <div className="relative h-full w-full">
      <div ref={containerRef} className="h-full w-full" aria-label="Peta interaktif Karawang" />

      {cursorInfo && (
        <div className="pointer-events-none absolute bottom-2 left-1/2 z-10 hidden -translate-x-1/2 rounded-md border border-border bg-background/90 px-2.5 py-1 text-[11px] text-foreground shadow-sm backdrop-blur-sm sm:block">
          <span className="tabular-nums">
            {cursorInfo.lat.toFixed(5)}° LS/LU, {cursorInfo.lon.toFixed(5)}° BT · Z{" "}
            {cursorInfo.zoom.toFixed(1)}
          </span>
        </div>
      )}
    </div>
  );
}
