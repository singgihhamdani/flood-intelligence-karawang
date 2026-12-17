"use client";

import { useEffect, useRef, useState } from "react";
import {
  AttributionControl,
  Map as MapLibreMap,
  NavigationControl,
  ScaleControl,
  setWorkerUrl,
  type ExpressionSpecification,
  type GeoJSONSource,
  type MapMouseEvent,
} from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { AlertTriangle } from "lucide-react";

import { getBasemapOption } from "@/features/map/basemaps";
import { computeCanonicalZOrder, computeHitTestPriority } from "@/features/map/layer-order";
import {
  OPEN_BUILDINGS_DEFAULT_HEIGHT_M,
  OPEN_BUILDINGS_LAYER_SLUG,
  assessWebGl3dCapability,
  prefersReducedMotion,
  sync3dBasemapBuildings,
  sync3dTerrainAndHillshade,
} from "@/features/map/terrain-3d";
import type { MapLayer, RegionCurrent } from "@/lib/api/types";
import { useMapStore } from "@/stores/map-store";

type GeoJsonPayload = Exclude<Parameters<GeoJSONSource["setData"]>[0], string>;

interface MapCanvasProps {
  region: RegionCurrent | undefined;
  layers: MapLayer[];
  onCursorChange?: (info: { lon: number; lat: number; zoom: number }) => void;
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

function syncApproxBoundaryOverlay(map: MapLibreMap, region: RegionCurrent | undefined) {
  if (!region || !region.default_view.is_approximate) {
    if (map.getLayer(APPROX_BBOX_LINE_ID)) {
      map.removeLayer(APPROX_BBOX_LINE_ID);
    }
    if (map.getLayer(APPROX_BBOX_FILL_ID)) {
      map.removeLayer(APPROX_BBOX_FILL_ID);
    }
    if (map.getSource(APPROX_BBOX_SOURCE_ID)) {
      map.removeSource(APPROX_BBOX_SOURCE_ID);
    }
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

function buildMatchColorExpression(
  style: Record<string, unknown>,
  fallbackColor: string,
): string | ExpressionSpecification {
  const classProperty = typeof style.classProperty === "string" ? style.classProperty : null;
  const classColors =
    style.classColors && typeof style.classColors === "object"
      ? (style.classColors as Record<string, unknown>)
      : null;

  if (!classProperty || !classColors) {
    return fallbackColor;
  }

  const entries = Object.entries(classColors).filter(
    (pair): pair is [string, string] => typeof pair[1] === "string",
  );
  if (entries.length === 0) {
    return fallbackColor;
  }

  const expr: unknown[] = ["match", ["get", classProperty]];
  for (const [key, color] of entries) {
    expr.push(key, color);
  }
  expr.push(fallbackColor);
  return expr as ExpressionSpecification;
}

/**
 * Re-applies canonical bottom-to-top MapLibre Z-order (Raster -> Polygon -> Line -> Point)
 * so asynchronous GeoJSON fetches can never draw polygons over lines or points.
 */
function enforceOverlayZOrder(map: MapLibreMap, layers: MapLayer[]) {
  const orderedIds = computeCanonicalZOrder(layers);
  for (const layerId of orderedIds) {
    if (map.getLayer(layerId)) {
      map.moveLayer(layerId);
    }
  }
}

export default function MapCanvas({ region, layers, onCursorChange }: MapCanvasProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const styleReadyRef = useRef(false);
  const geojsonCacheRef = useRef<Record<string, GeoJsonPayload>>({});
  const pendingGeojsonRef = useRef(0);
  const lastCommandIdRef = useRef<number>(0);

  const onCursorChangeRef = useRef(onCursorChange);
  const layersRef = useRef(layers);
  const basemapId = useMapStore((s) => s.basemapId);
  const visibleLayers = useMapStore((s) => s.visibleLayers);
  const layerOpacities = useMapStore((s) => s.layerOpacities);
  const is3dMode = useMapStore((s) => s.is3dMode);
  const terrainExaggeration = useMapStore((s) => s.terrainExaggeration);
  const show3dBuildings = useMapStore((s) => s.show3dBuildings);
  const viewCommand = useMapStore((s) => s.viewCommand);
  const setInspectedFeature = useMapStore((s) => s.setInspectedFeature);
  const setWebgl3dFallback = useMapStore((s) => s.setWebgl3dFallback);
  const setLayerLoadError = useMapStore((s) => s.setLayerLoadError);

  const visibleLayersRef = useRef(visibleLayers);
  const is3dModeRef = useRef(is3dMode);
  const setInspectedFeatureRef = useRef(setInspectedFeature);

  useEffect(() => {
    onCursorChangeRef.current = onCursorChange;
  }, [onCursorChange]);

  useEffect(() => {
    layersRef.current = layers;
  }, [layers]);

  useEffect(() => {
    visibleLayersRef.current = visibleLayers;
  }, [visibleLayers]);

  useEffect(() => {
    is3dModeRef.current = is3dMode;
  }, [is3dMode]);

  useEffect(() => {
    setInspectedFeatureRef.current = setInspectedFeature;
  }, [setInspectedFeature]);

  const [webglError, setWebglError] = useState<string | null>(null);
  const [styleRevision, setStyleRevision] = useState(0);
  const [isMapIdle, setIsMapIdle] = useState(false);

  // Initialize MapLibre once on client mount
  useEffect(() => {
    const container = containerRef.current;
    if (!container || mapRef.current) {
      return;
    }

    // MapLibre v6 resolves ./maplibre-gl-worker.mjs relative to import.meta.url, which breaks
    // under Next.js Turbopack chunks; serve the official ESM worker from /public instead.
    setWorkerUrl("/maplibre-gl-worker.mjs");

    const capability = assessWebGl3dCapability();
    if (!capability.supported) {
      const message =
        capability.reason ?? "WebGL tidak tersedia di browser ini untuk memuat peta MapLibre.";
      setWebgl3dFallback({ supported: false, reason: message, forceTo2d: true });
      queueMicrotask(() => setWebglError(message));
      return;
    }
    if (capability.prefer2d && capability.reason && !useMapStore.getState().webgl3dOverride) {
      setWebgl3dFallback({
        supported: true,
        reason: capability.reason,
        forceTo2d: useMapStore.getState().is3dMode,
      });
    }

    const defaultBbox: [number, number, number, number] = region?.default_view.bbox ?? [
      107.08, -6.6, 107.65, -5.93,
    ];
    const [minLon, minLat, maxLon, maxLat] = defaultBbox;
    const basemap = getBasemapOption(useMapStore.getState().basemapId);

    let map: MapLibreMap;
    try {
      map = new MapLibreMap({
        container,
        style: basemap.style,
        bounds: [
          [minLon, minLat],
          [maxLon, maxLat],
        ],
        fitBoundsOptions: {
          padding: { top: 64, bottom: 56, left: 48, right: 48 },
        },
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

    // Order bottom-right controls bottom-to-top: attribution flush at bottom, scale above, zoom on top.
    map.addControl(new AttributionControl({ compact: true }), "bottom-right");
    map.addControl(new ScaleControl({ maxWidth: 120, unit: "metric" }), "bottom-right");
    map.addControl(new NavigationControl({ visualizePitch: true }), "bottom-right");

    const getMountedInteractiveTargets = () => {
      if (!styleReadyRef.current) {
        return [];
      }
      return computeHitTestPriority(layersRef.current, visibleLayersRef.current)
        .map((target) => {
          if (target.layer.layer_type === "vector_tiles" && is3dModeRef.current) {
            return {
              ...target,
              mapLayerId: `fip-mvt-extrusion-${target.layer.slug}`,
            };
          }
          return target;
        })
        .filter((target) => Boolean(map.getLayer(target.mapLayerId)));
    };

    const onStyleLoad = () => {
      styleReadyRef.current = true;
      syncApproxBoundaryOverlay(map, region);
      setIsMapIdle(false);
      setStyleRevision((rev) => rev + 1);
    };

    const onMoveStart = () => {
      setIsMapIdle(false);
    };

    const onMapIdle = () => {
      if (styleReadyRef.current && pendingGeojsonRef.current === 0) {
        setIsMapIdle(true);
      }
    };

    const onMouseMove = (event: MapMouseEvent) => {
      onCursorChangeRef.current?.({
        lon: event.lngLat.lng,
        lat: event.lngLat.lat,
        zoom: map.getZoom(),
      });

      const targets = getMountedInteractiveTargets();
      if (targets.length === 0) {
        map.getCanvas().style.cursor = "";
        return;
      }
      const hits = map.queryRenderedFeatures(event.point, {
        layers: targets.map((t) => t.mapLayerId),
      });
      map.getCanvas().style.cursor = hits.length > 0 ? "pointer" : "";
    };

    // Single centralized click handler with strict Point -> Line -> Polygon priority.
    const onMapClick = (event: MapMouseEvent) => {
      const targets = getMountedInteractiveTargets();
      if (targets.length === 0) {
        return;
      }
      const hits = map.queryRenderedFeatures(event.point, {
        layers: targets.map((t) => t.mapLayerId),
      });
      if (hits.length === 0) {
        return;
      }

      for (const target of targets) {
        const matched = hits.find((feat) => feat.layer?.id === target.mapLayerId);
        if (matched) {
          setInspectedFeatureRef.current({
            layerSlug: target.layer.slug,
            layerName: target.layer.name,
            properties: (matched.properties ?? {}) as Record<string, unknown>,
            lngLat: [event.lngLat.lng, event.lngLat.lat],
          });
          return;
        }
      }
    };

    const onWebglContextLost = (event: { preventDefault?: () => void }) => {
      event.preventDefault?.();
      setWebgl3dFallback({
        supported: true,
        reason:
          "Konteks WebGL terputus saat merender peta. Mode dialihkan otomatis ke 2D agar tetap stabil.",
        forceTo2d: true,
      });
    };

    const canvas = map.getCanvas();
    canvas.addEventListener("webglcontextlost", onWebglContextLost, false);

    map.on("style.load", onStyleLoad);
    map.on("movestart", onMoveStart);
    map.on("idle", onMapIdle);
    map.on("mousemove", onMouseMove);
    map.on("click", onMapClick);
    map.on("zoomend", () => {
      const center = map.getCenter();
      onCursorChangeRef.current?.({
        lon: center.lng,
        lat: center.lat,
        zoom: map.getZoom(),
      });
    });

    mapRef.current = map;

    return () => {
      styleReadyRef.current = false;
      canvas.removeEventListener("webglcontextlost", onWebglContextLost, false);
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
    syncApproxBoundaryOverlay(map, region);
  }, [region, styleRevision]);

  // Synchronize MapLibre 3D Terrain-RGB (Terrarium), dynamic WebGL hillshade, and 3D buildings
  const staticHillshadeActive = Boolean(visibleLayers["karawang-hillshade-glo30"]);
  const thematicBuildingsActive = Boolean(visibleLayers[OPEN_BUILDINGS_LAYER_SLUG]);
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !styleReadyRef.current) {
      return;
    }

    sync3dTerrainAndHillshade(map, {
      is3dMode,
      terrainTileUrl: region?.terrain_tile_url ?? null,
      terrainExaggeration,
      staticHillshadeActive,
    });
    sync3dBasemapBuildings(map, {
      is3dMode,
      show3dBuildings,
      thematicBuildingsActive,
    });
    enforceOverlayZOrder(map, layersRef.current);
  }, [
    is3dMode,
    terrainExaggeration,
    show3dBuildings,
    staticHillshadeActive,
    thematicBuildingsActive,
    region?.terrain_tile_url,
    styleRevision,
  ]);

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

    const reducedMotion = prefersReducedMotion();

    if (viewCommand.bbox) {
      const [minLon, minLat, maxLon, maxLat] = viewCommand.bbox;
      map.fitBounds(
        [
          [minLon, minLat],
          [maxLon, maxLat],
        ],
        {
          padding: { top: 64, bottom: 56, left: 48, right: 48 },
          duration: reducedMotion ? 0 : 750,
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
      duration: reducedMotion ? 0 : 600,
    });
  }, [viewCommand]);

  // Sync available GeoJSON & Raster Tile (TiTiler COG) layers with deterministic Z-order
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !styleReadyRef.current) {
      return;
    }

    let cancelled = false;

    const syncRasterLayer = (layer: MapLayer) => {
      const tileTemplate =
        typeof layer.source_config.tile_url_template === "string"
          ? layer.source_config.tile_url_template
          : null;
      if (!tileTemplate) {
        return;
      }

      const sourceId = `fip-raster-src-${layer.slug}`;
      const rasterLayerId = `fip-raster-${layer.slug}`;
      const isVisible = Boolean(visibleLayers[layer.slug]);
      const opacity = layerOpacities[layer.slug] ?? layer.default_opacity;

      if (!isVisible) {
        if (map.getLayer(rasterLayerId)) {
          map.setLayoutProperty(rasterLayerId, "visibility", "none");
        }
        return;
      }

      if (!map.getSource(sourceId)) {
        const absoluteUrl =
          typeof window !== "undefined" && tileTemplate.startsWith("/")
            ? `${window.location.origin}${tileTemplate}`
            : tileTemplate;
        const rasterBounds = region?.hydro_view.bbox ?? region?.default_view.bbox;
        map.addSource(sourceId, {
          type: "raster",
          tiles: [absoluteUrl],
          tileSize:
            typeof layer.source_config.tile_size === "number" ? layer.source_config.tile_size : 256,
          maxzoom: 14,
          ...(rasterBounds ? { bounds: rasterBounds } : {}),
        });
      }

      if (!map.getLayer(rasterLayerId)) {
        map.addLayer({
          id: rasterLayerId,
          type: "raster",
          source: sourceId,
          paint: {
            "raster-opacity": opacity,
          },
        });
      } else {
        map.setLayoutProperty(rasterLayerId, "visibility", "visible");
        map.setPaintProperty(rasterLayerId, "raster-opacity", opacity);
      }
      enforceOverlayZOrder(map, layersRef.current);
    };

    const syncGeoJsonLayer = async (layer: MapLayer) => {
      const endpoint =
        typeof layer.source_config.endpoint === "string" ? layer.source_config.endpoint : null;
      if (!endpoint) {
        return;
      }

      const geomType =
        typeof layer.source_config.geometry_type === "string"
          ? layer.source_config.geometry_type
          : "polygon";
      const sourceId = `fip-src-${layer.slug}`;
      const fillLayerId = `fip-fill-${layer.slug}`;
      const lineLayerId = `fip-line-${layer.slug}`;
      const circleLayerId = `fip-circle-${layer.slug}`;
      const villageSourceId = `fip-src-${layer.slug}-villages`;
      const villageLineId = `fip-line-${layer.slug}-villages`;

      const isVisible = Boolean(visibleLayers[layer.slug]);
      const opacity = layerOpacities[layer.slug] ?? layer.default_opacity;

      if (!isVisible) {
        for (const lid of [fillLayerId, lineLayerId, circleLayerId, villageLineId]) {
          if (map.getLayer(lid)) {
            map.setLayoutProperty(lid, "visibility", "none");
          }
        }
        return;
      }

      let fc = geojsonCacheRef.current[layer.slug];
      if (!fc) {
        pendingGeojsonRef.current += 1;
        setIsMapIdle(false);
        try {
          const resp = await fetch(endpoint, { credentials: "same-origin" });
          if (!resp.ok) {
            if (!cancelled) {
              setLayerLoadError(layer.slug, `Gagal memuat layer (HTTP ${resp.status}).`);
            }
            return;
          }
          fc = (await resp.json()) as GeoJsonPayload;
          if (cancelled) {
            return;
          }
          geojsonCacheRef.current[layer.slug] = fc;
          setLayerLoadError(layer.slug, null);
        } catch {
          if (!cancelled) {
            setLayerLoadError(layer.slug, "Koneksi gagal saat mengunduh GeoJSON layer.");
          }
          return;
        } finally {
          pendingGeojsonRef.current = Math.max(0, pendingGeojsonRef.current - 1);
          if (
            pendingGeojsonRef.current === 0 &&
            mapRef.current &&
            styleReadyRef.current &&
            mapRef.current.loaded() &&
            mapRef.current.areTilesLoaded()
          ) {
            setIsMapIdle(true);
          }
        }
      }

      if (!mapRef.current || !styleReadyRef.current) {
        return;
      }

      if (!map.getSource(sourceId)) {
        map.addSource(sourceId, { type: "geojson", data: fc });
      }

      if (geomType === "point") {
        const colorExpr = buildMatchColorExpression(layer.style, "#2563EB");
        const radius =
          typeof layer.style.circleRadius === "number" ? layer.style.circleRadius : 4.5;
        if (!map.getLayer(circleLayerId)) {
          map.addLayer({
            id: circleLayerId,
            type: "circle",
            source: sourceId,
            paint: {
              "circle-radius": radius,
              "circle-color": colorExpr,
              "circle-opacity": opacity,
              "circle-stroke-width": 1.2,
              "circle-stroke-color": "#FFFFFF",
            },
          });
        } else {
          map.setLayoutProperty(circleLayerId, "visibility", "visible");
          map.setPaintProperty(circleLayerId, "circle-opacity", opacity);
        }
        enforceOverlayZOrder(map, layersRef.current);
        return;
      }

      if (geomType === "line") {
        const colorExpr = buildMatchColorExpression(
          layer.style,
          typeof layer.style.lineColor === "string" ? layer.style.lineColor : "#0284C7",
        );
        const lineWidth = typeof layer.style.lineWidth === "number" ? layer.style.lineWidth : 1.8;
        if (!map.getLayer(lineLayerId)) {
          map.addLayer({
            id: lineLayerId,
            type: "line",
            source: sourceId,
            paint: {
              "line-color": colorExpr,
              "line-width": lineWidth,
              "line-opacity": opacity,
            },
          });
        } else {
          map.setLayoutProperty(lineLayerId, "visibility", "visible");
          map.setPaintProperty(lineLayerId, "line-opacity", opacity);
        }
        enforceOverlayZOrder(map, layersRef.current);
        return;
      }

      // Default: polygon layer (fill + crisp outline)
      const fillColor = buildMatchColorExpression(
        layer.style,
        typeof layer.style.fillColor === "string" ? layer.style.fillColor : "#2563EB",
      );
      const lineColor =
        typeof layer.style.lineColor === "string" ? layer.style.lineColor : "#1E40AF";
      const baseFillOpacity =
        typeof layer.style.fillOpacity === "number" ? layer.style.fillOpacity : 0.25;
      const lineWidth = typeof layer.style.lineWidth === "number" ? layer.style.lineWidth : 1.5;
      const computedFillOpacity = Math.min(
        0.85,
        baseFillOpacity * (opacity / Math.max(layer.default_opacity, 0.1)),
      );

      if (!map.getLayer(fillLayerId)) {
        map.addLayer({
          id: fillLayerId,
          type: "fill",
          source: sourceId,
          paint: {
            "fill-color": fillColor,
            "fill-opacity": computedFillOpacity,
          },
        });
      } else {
        map.setLayoutProperty(fillLayerId, "visibility", "visible");
        map.setPaintProperty(fillLayerId, "fill-opacity", computedFillOpacity);
      }

      if (!map.getLayer(lineLayerId)) {
        map.addLayer({
          id: lineLayerId,
          type: "line",
          source: sourceId,
          paint: {
            "line-color": lineColor,
            "line-width": lineWidth,
            "line-opacity": Math.min(1, opacity),
          },
        });
      } else {
        map.setLayoutProperty(lineLayerId, "visibility", "visible");
        map.setPaintProperty(lineLayerId, "line-opacity", Math.min(1, opacity));
      }

      // Optional village inner borders for admin boundaries layer at zoom >= 10.5
      const villageEndpoint =
        typeof layer.source_config.village_endpoint === "string"
          ? layer.source_config.village_endpoint
          : null;
      if (villageEndpoint) {
        const villageCacheKey = `${layer.slug}__villages`;
        let vfc = geojsonCacheRef.current[villageCacheKey];
        if (!vfc) {
          pendingGeojsonRef.current += 1;
          setIsMapIdle(false);
          try {
            const vResp = await fetch(villageEndpoint, { credentials: "same-origin" });
            if (vResp.ok) {
              vfc = (await vResp.json()) as GeoJsonPayload;
              if (!cancelled) {
                geojsonCacheRef.current[villageCacheKey] = vfc;
              }
            }
          } catch {
            // Optional enhancement; ignore transient fetch failure.
          } finally {
            pendingGeojsonRef.current = Math.max(0, pendingGeojsonRef.current - 1);
          }
        }
        if (vfc && !cancelled && mapRef.current && styleReadyRef.current) {
          if (!map.getSource(villageSourceId)) {
            map.addSource(villageSourceId, { type: "geojson", data: vfc });
          }
          if (!map.getLayer(villageLineId)) {
            map.addLayer({
              id: villageLineId,
              type: "line",
              source: villageSourceId,
              minzoom: 10.5,
              paint: {
                "line-color": "#64748B",
                "line-width": 0.75,
                "line-dasharray": [2, 2],
                "line-opacity": Math.min(0.85, opacity),
              },
            });
          } else {
            map.setLayoutProperty(villageLineId, "visibility", "visible");
            map.setPaintProperty(villageLineId, "line-opacity", Math.min(0.85, opacity));
          }
        }
      }

      enforceOverlayZOrder(map, layersRef.current);
    };

    const syncVectorTileLayer = (layer: MapLayer) => {
      const tileTemplate =
        typeof layer.source_config.tile_url_template === "string"
          ? layer.source_config.tile_url_template
          : null;
      const sourceLayer =
        typeof layer.source_config.source_layer === "string"
          ? layer.source_config.source_layer
          : "buildings";
      if (!tileTemplate) {
        return;
      }

      const sourceId = `fip-mvt-src-${layer.slug}`;
      const fillId = `fip-mvt-fill-${layer.slug}`;
      const lineId = `fip-mvt-line-${layer.slug}`;
      const extrudeId = `fip-mvt-extrusion-${layer.slug}`;

      const isVisible = Boolean(visibleLayers[layer.slug]);
      const opacity = layerOpacities[layer.slug] ?? layer.default_opacity;
      const normalColor =
        typeof layer.style.fillColor === "string" ? layer.style.fillColor : "#64748B";
      const hotspotColor =
        typeof layer.style.hotspotColor === "string" ? layer.style.hotspotColor : "#EA580C";
      const outlineColor =
        typeof layer.style.lineColor === "string" ? layer.style.lineColor : "#334155";
      const defaultHeight =
        typeof layer.source_config.extrusion_height_m === "number"
          ? layer.source_config.extrusion_height_m
          : OPEN_BUILDINGS_DEFAULT_HEIGHT_M;

      if (!isVisible) {
        for (const lid of [fillId, lineId, extrudeId]) {
          if (map.getLayer(lid)) {
            map.setLayoutProperty(lid, "visibility", "none");
          }
        }
        return;
      }

      if (!map.getSource(sourceId)) {
        const absoluteUrl =
          typeof window !== "undefined" && tileTemplate.startsWith("/")
            ? `${window.location.origin}${tileTemplate}`
            : tileTemplate;
        const mvtBounds = region?.default_view.bbox;
        map.addSource(sourceId, {
          type: "vector",
          tiles: [absoluteUrl],
          minzoom: Math.max(13, Math.floor(layer.min_zoom || 13)),
          maxzoom: 17,
          ...(mvtBounds ? { bounds: mvtBounds } : {}),
        });
      }

      const colorExpr: ExpressionSpecification = [
        "case",
        ["==", ["get", "in_active_hotspot"], true],
        hotspotColor,
        normalColor,
      ];

      if (!map.getLayer(fillId)) {
        map.addLayer({
          id: fillId,
          type: "fill",
          source: sourceId,
          "source-layer": sourceLayer,
          minzoom: 13,
          layout: {
            visibility: is3dMode ? "none" : "visible",
          },
          paint: {
            "fill-color": colorExpr,
            "fill-opacity": opacity,
          },
        });
      } else {
        map.setLayoutProperty(fillId, "visibility", is3dMode ? "none" : "visible");
        map.setPaintProperty(fillId, "fill-opacity", opacity);
      }

      if (!map.getLayer(lineId)) {
        map.addLayer({
          id: lineId,
          type: "line",
          source: sourceId,
          "source-layer": sourceLayer,
          minzoom: 14,
          layout: {
            visibility: is3dMode ? "none" : "visible",
          },
          paint: {
            "line-color": outlineColor,
            "line-width": 0.6,
            "line-opacity": Math.min(0.85, opacity),
          },
        });
      } else {
        map.setLayoutProperty(lineId, "visibility", is3dMode ? "none" : "visible");
      }

      if (!map.getLayer(extrudeId)) {
        map.addLayer({
          id: extrudeId,
          type: "fill-extrusion",
          source: sourceId,
          "source-layer": sourceLayer,
          minzoom: 13,
          layout: {
            visibility: is3dMode ? "visible" : "none",
          },
          paint: {
            "fill-extrusion-color": colorExpr,
            "fill-extrusion-height": ["coalesce", ["get", "height_m"], defaultHeight],
            "fill-extrusion-base": 0,
            "fill-extrusion-opacity": Math.min(0.92, opacity),
          },
        });
      } else {
        map.setLayoutProperty(extrudeId, "visibility", is3dMode ? "visible" : "none");
        map.setPaintProperty(extrudeId, "fill-extrusion-opacity", Math.min(0.92, opacity));
      }

      enforceOverlayZOrder(map, layersRef.current);
    };

    for (const layer of layers) {
      if (layer.status !== "available" && layer.status !== "stale") {
        continue;
      }
      if (layer.layer_type === "raster_tiles") {
        syncRasterLayer(layer);
      } else if (layer.layer_type === "vector_tiles") {
        syncVectorTileLayer(layer);
      } else if (layer.layer_type === "geojson") {
        void syncGeoJsonLayer(layer);
      }
    }

    return () => {
      cancelled = true;
    };
  }, [layers, visibleLayers, layerOpacities, styleRevision, region, is3dMode, setLayerLoadError]);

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
      <div
        ref={containerRef}
        className="h-full w-full"
        aria-label="Peta interaktif Karawang"
        data-map-idle={isMapIdle ? "true" : "false"}
        data-3d-mode={is3dMode ? "true" : "false"}
      />
    </div>
  );
}
