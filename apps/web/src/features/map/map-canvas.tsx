"use client";

import { useEffect, useRef, useState } from "react";
import {
  AttributionControl,
  Map as MapLibreMap,
  Marker,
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
import {
  CRITICAL_FACILITIES_LAYER_SLUG,
  FACILITY_TYPE_DISPLAY,
  buildFacilityCircleRadiusExpression,
  buildFacilityMapLibreFilter,
  buildFacilitySortKeyExpression,
} from "@/features/map/facility-filters";
import { computeCanonicalZOrder, computeHitTestPriority } from "@/features/map/layer-order";
import {
  buildFloodEventReplayFilter,
  FLOOD_EVENTS_LAYER_SLUG,
} from "@/features/map/replay-filters";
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

const SELECTION_SOURCE_ID = "fip-selection-highlight-src";
const SELECTION_FILL_ID = "fip-selection-highlight-fill";
const SELECTION_LINE_CASING_ID = "fip-selection-highlight-line-casing";
const SELECTION_LINE_ID = "fip-selection-highlight-line";
const SELECTION_POINT_RING_ID = "fip-selection-highlight-point-ring";
const SELECTION_POINT_CORE_ID = "fip-selection-highlight-point-core";

const SELECTION_LAYER_IDS = [
  SELECTION_FILL_ID,
  SELECTION_LINE_CASING_ID,
  SELECTION_LINE_ID,
  SELECTION_POINT_RING_ID,
  SELECTION_POINT_CORE_ID,
] as const;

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
  for (const selId of SELECTION_LAYER_IDS) {
    if (map.getLayer(selId)) {
      map.moveLayer(selId);
    }
  }
}

function syncSelectionHighlight(
  map: MapLibreMap,
  inspectedFeature: {
    geometry?: { type: string; coordinates?: unknown; geometries?: unknown } | null;
    lngLat?: [number, number];
  } | null,
) {
  const geometry =
    inspectedFeature?.geometry ??
    (inspectedFeature?.lngLat
      ? { type: "Point", coordinates: inspectedFeature.lngLat }
      : null);

  const fc: GeoJsonPayload = geometry
    ? ({
        type: "FeatureCollection",
        features: [
          {
            type: "Feature",
            properties: {},
            geometry,
          },
        ],
      } as GeoJsonPayload)
    : { type: "FeatureCollection", features: [] };

  const existing = map.getSource(SELECTION_SOURCE_ID) as GeoJSONSource | undefined;
  if (!existing) {
    map.addSource(SELECTION_SOURCE_ID, { type: "geojson", data: fc });
    map.addLayer({
      id: SELECTION_FILL_ID,
      type: "fill",
      source: SELECTION_SOURCE_ID,
      filter: ["in", ["geometry-type"], ["literal", ["Polygon", "MultiPolygon"]]],
      paint: {
        "fill-color": "#2563EB",
        "fill-opacity": 0.16,
      },
    });
    map.addLayer({
      id: SELECTION_LINE_CASING_ID,
      type: "line",
      source: SELECTION_SOURCE_ID,
      filter: [
        "in",
        ["geometry-type"],
        ["literal", ["Polygon", "MultiPolygon", "LineString", "MultiLineString"]],
      ],
      paint: {
        "line-color": "#FFFFFF",
        "line-width": 5,
        "line-opacity": 0.9,
      },
    });
    map.addLayer({
      id: SELECTION_LINE_ID,
      type: "line",
      source: SELECTION_SOURCE_ID,
      filter: [
        "in",
        ["geometry-type"],
        ["literal", ["Polygon", "MultiPolygon", "LineString", "MultiLineString"]],
      ],
      paint: {
        "line-color": "#2563EB",
        "line-width": 2.8,
        "line-opacity": 0.98,
      },
    });
    map.addLayer({
      id: SELECTION_POINT_RING_ID,
      type: "circle",
      source: SELECTION_SOURCE_ID,
      filter: ["in", ["geometry-type"], ["literal", ["Point", "MultiPoint"]]],
      paint: {
        "circle-radius": 11,
        "circle-color": "rgba(37, 99, 235, 0.16)",
        "circle-stroke-color": "#2563EB",
        "circle-stroke-width": 2.5,
      },
    });
    map.addLayer({
      id: SELECTION_POINT_CORE_ID,
      type: "circle",
      source: SELECTION_SOURCE_ID,
      filter: ["in", ["geometry-type"], ["literal", ["Point", "MultiPoint"]]],
      paint: {
        "circle-radius": 4,
        "circle-color": "#FFFFFF",
        "circle-stroke-color": "#2563EB",
        "circle-stroke-width": 2,
      },
    });
  } else {
    existing.setData(fc);
  }
}

export default function MapCanvas({ region, layers, onCursorChange }: MapCanvasProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const styleReadyRef = useRef(false);
  const geojsonCacheRef = useRef<Record<string, GeoJsonPayload>>({});
  const lastLayerRevisionsRef = useRef<Record<string, number>>({});
  const editMarkerRef = useRef<Marker | null>(null);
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
  const facilityCategories = useMapStore((s) => s.facilityCategories);
  const facilityWithinRegionOnly = useMapStore((s) => s.facilityWithinRegionOnly);
  const layerDataRevisions = useMapStore((s) => s.layerDataRevisions);
  const mapInteractionMode = useMapStore((s) => s.mapInteractionMode);
  const inspectedFeature = useMapStore((s) => s.inspectedFeature);
  const pendingFocusTarget = useMapStore((s) => s.pendingFocusTarget);
  const replayActive = useMapStore((s) => s.replayActive);
  const replayMonth = useMapStore((s) => s.replayMonth);
  const replayMode = useMapStore((s) => s.replayMode);
  const setInspectedFeature = useMapStore((s) => s.setInspectedFeature);
  const setPendingFocusTarget = useMapStore((s) => s.setPendingFocusTarget);
  const toggleFacilityCategory = useMapStore((s) => s.toggleFacilityCategory);
  const setFacilityWithinRegionOnly = useMapStore((s) => s.setFacilityWithinRegionOnly);
  const cancelMapInteraction = useMapStore((s) => s.cancelMapInteraction);
  const setPickedLngLat = useMapStore((s) => s.setPickedLngLat);
  const setWebgl3dFallback = useMapStore((s) => s.setWebgl3dFallback);
  const setLayerLoadError = useMapStore((s) => s.setLayerLoadError);

  const visibleLayersRef = useRef(visibleLayers);
  const is3dModeRef = useRef(is3dMode);
  const mapInteractionModeRef = useRef(mapInteractionMode);
  const setInspectedFeatureRef = useRef(setInspectedFeature);
  const setPickedLngLatRef = useRef(setPickedLngLat);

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

  useEffect(() => {
    mapInteractionModeRef.current = mapInteractionMode;
  }, [mapInteractionMode]);

  useEffect(() => {
    setPickedLngLatRef.current = setPickedLngLat;
  }, [setPickedLngLat]);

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
      const zoom = map.getZoom();
      const baseTargets = computeHitTestPriority(layersRef.current, visibleLayersRef.current).flatMap(
        (target) => {
          if (target.layer.layer_type === "vector_tiles" && is3dModeRef.current) {
            return [
              {
                ...target,
                mapLayerId: `fip-mvt-extrusion-${target.layer.slug}`,
              },
            ];
          }
          if (
            target.layer.slug === "karawang-admin-boundaries" &&
            zoom >= 10 &&
            map.getLayer(`fip-fill-${target.layer.slug}-villages`)
          ) {
            return [
              {
                ...target,
                mapLayerId: `fip-fill-${target.layer.slug}-villages`,
                layer: {
                  ...target.layer,
                  name: "Desa / Kelurahan Karawang",
                },
              },
              target,
            ];
          }
          return [target];
        },
      );
      return baseTargets.filter((target) => Boolean(map.getLayer(target.mapLayerId)));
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

      if (mapInteractionModeRef.current.kind !== "inspect") {
        map.getCanvas().style.cursor = "crosshair";
        return;
      }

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
      if (mapInteractionModeRef.current.kind !== "inspect") {
        setPickedLngLatRef.current([event.lngLat.lng, event.lngLat.lat]);
        return;
      }

      const targets = getMountedInteractiveTargets();
      if (targets.length === 0) {
        return;
      }
      const hits = map.queryRenderedFeatures(event.point, {
        layers: targets.map((t) => t.mapLayerId),
      });
      if (hits.length === 0) {
        setInspectedFeatureRef.current(null);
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
            geometry: matched.geometry
              ? ({
                  type: matched.geometry.type,
                  ...("coordinates" in matched.geometry
                    ? { coordinates: matched.geometry.coordinates }
                    : {}),
                  ...("geometries" in matched.geometry
                    ? { geometries: matched.geometry.geometries }
                    : {}),
                } as { type: string; coordinates?: unknown; geometries?: unknown })
              : null,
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
      editMarkerRef.current?.remove();
      editMarkerRef.current = null;
      canvas.removeEventListener("webglcontextlost", onWebglContextLost, false);
      map.remove();
      mapRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Sync draggable pin marker for create_facility / move_facility interaction modes
  useEffect(() => {
    const map = mapRef.current;
    if (!map) {
      return;
    }

    const pickedLngLat =
      mapInteractionMode.kind === "create_facility" ||
      mapInteractionMode.kind === "move_facility" ||
      mapInteractionMode.kind === "create_flood_event" ||
      mapInteractionMode.kind === "move_flood_event"
        ? mapInteractionMode.pickedLngLat
        : null;

    if (mapInteractionMode.kind !== "inspect") {
      map.getCanvas().style.cursor = "crosshair";
    } else {
      map.getCanvas().style.cursor = "";
    }

    if (!pickedLngLat) {
      editMarkerRef.current?.remove();
      editMarkerRef.current = null;
      return;
    }

    if (!editMarkerRef.current) {
      const marker = new Marker({ color: "#2563EB", draggable: true })
        .setLngLat(pickedLngLat)
        .addTo(map);
      marker.on("dragend", () => {
        const pos = marker.getLngLat();
        setPickedLngLatRef.current([pos.lng, pos.lat]);
      });
      editMarkerRef.current = marker;
    } else {
      editMarkerRef.current.setLngLat(pickedLngLat);
    }
  }, [mapInteractionMode]);

  // Sync selection highlight overlay on top of all map layers
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !styleReadyRef.current) {
      return;
    }
    syncSelectionHighlight(map, inspectedFeature);
    enforceOverlayZOrder(map, layersRef.current);
  }, [inspectedFeature, styleRevision]);

  const resolvePendingFocusFromGeoJson = (layer: MapLayer, fc: GeoJsonPayload) => {
    const target = useMapStore.getState().pendingFocusTarget;
    if (!target || target.layerSlug !== layer.slug) {
      return;
    }
    if (fc.type !== "FeatureCollection" || !Array.isArray(fc.features)) {
      return;
    }
    type SimpleGeoFeature = {
      id?: string | number;
      properties?: Record<string, unknown> | null;
      geometry?: { type: string; coordinates?: unknown; geometries?: unknown } | null;
    };
    const features = fc.features as SimpleGeoFeature[];
    const matched = features.find((feat) => {
      const propId =
        feat.properties && typeof feat.properties === "object" ? feat.properties.id : undefined;
      return String(propId ?? "") === target.featureId || String(feat.id ?? "") === target.featureId;
    });
    if (!matched) {
      return;
    }

    const props = (matched.properties ?? {}) as Record<string, unknown>;
    if (layer.slug === CRITICAL_FACILITIES_LAYER_SLUG) {
      const facType = typeof props.facility_type === "string" ? props.facility_type : null;
      const catId = facType ? FACILITY_TYPE_DISPLAY[facType]?.categoryId : undefined;
      if (catId && !useMapStore.getState().facilityCategories[catId]) {
        toggleFacilityCategory(catId, true);
      }
      if (props.in_admin_region === false && useMapStore.getState().facilityWithinRegionOnly) {
        setFacilityWithinRegionOnly(false);
      }
    }

    let lngLat: [number, number] | undefined;
    if (
      matched.geometry &&
      matched.geometry.type === "Point" &&
      Array.isArray(matched.geometry.coordinates) &&
      matched.geometry.coordinates.length >= 2
    ) {
      lngLat = [Number(matched.geometry.coordinates[0]), Number(matched.geometry.coordinates[1])];
    } else if (typeof props.lon === "number" && typeof props.lat === "number") {
      lngLat = [props.lon, props.lat];
    }

    setInspectedFeature({
      layerSlug: layer.slug,
      layerName: layer.name,
      properties: props,
      lngLat,
      geometry: matched.geometry
        ? ({
            type: matched.geometry.type,
            ...("coordinates" in matched.geometry
              ? { coordinates: matched.geometry.coordinates }
              : {}),
            ...("geometries" in matched.geometry ? { geometries: matched.geometry.geometries } : {}),
          } as { type: string; coordinates?: unknown; geometries?: unknown })
        : null,
    });
    setPendingFocusTarget(null);
  };

  // Resolve pending deep-link focus immediately if GeoJSON is already cached
  useEffect(() => {
    if (!pendingFocusTarget || !styleReadyRef.current) {
      return;
    }
    const layer = layers.find((l) => l.slug === pendingFocusTarget.layerSlug);
    const cached = geojsonCacheRef.current[pendingFocusTarget.layerSlug];
    if (layer && cached) {
      resolvePendingFocusFromGeoJson(layer, cached);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pendingFocusTarget, layers, styleRevision]);

  // Press Escape to clear selection highlight or exit create/move pin mode
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape") {
        return;
      }
      if (mapInteractionModeRef.current.kind !== "inspect") {
        cancelMapInteraction();
      } else if (useMapStore.getState().inspectedFeature !== null) {
        setInspectedFeature(null);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [cancelMapInteraction, setInspectedFeature]);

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
      const villageFillId = `fip-fill-${layer.slug}-villages`;
      const villageLineId = `fip-line-${layer.slug}-villages`;
      const regencySourceId = `fip-src-${layer.slug}-regency`;
      const regencyLineId = `fip-line-${layer.slug}-regency`;

      const isVisible = Boolean(visibleLayers[layer.slug]);
      const opacity = layerOpacities[layer.slug] ?? layer.default_opacity;

      if (!isVisible) {
        for (const lid of [
          fillLayerId,
          lineLayerId,
          circleLayerId,
          villageFillId,
          villageLineId,
          regencyLineId,
        ]) {
          if (map.getLayer(lid)) {
            map.setLayoutProperty(lid, "visibility", "none");
          }
        }
        return;
      }

      const currentRev = layerDataRevisions[layer.slug] ?? 0;
      const lastRev = lastLayerRevisionsRef.current[layer.slug] ?? 0;
      const needsRefresh = currentRev !== lastRev;
      if (needsRefresh) {
        delete geojsonCacheRef.current[layer.slug];
      }

      let fc = geojsonCacheRef.current[layer.slug];
      if (!fc) {
        pendingGeojsonRef.current += 1;
        setIsMapIdle(false);
        try {
          const resp = await fetch(endpoint, {
            credentials: "same-origin",
            ...(needsRefresh ? { cache: "no-store" as RequestCache } : {}),
          });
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
          lastLayerRevisionsRef.current[layer.slug] = currentRev;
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

      const existingSource = map.getSource(sourceId) as GeoJSONSource | undefined;
      if (!existingSource) {
        map.addSource(sourceId, { type: "geojson", data: fc });
      } else if (needsRefresh) {
        existingSource.setData(fc);
      }

      resolvePendingFocusFromGeoJson(layer, fc);

      if (geomType === "point") {
        const colorExpr = buildMatchColorExpression(layer.style, "#2563EB");
        const isFacilities = layer.slug === CRITICAL_FACILITIES_LAYER_SLUG;
        const isFloodEvents = layer.slug === FLOOD_EVENTS_LAYER_SLUG;
        const radius: number | ExpressionSpecification = isFacilities
          ? buildFacilityCircleRadiusExpression()
          : isFloodEvents && replayActive
            ? 6.2
            : typeof layer.style.circleRadius === "number"
              ? layer.style.circleRadius
              : 4.5;
        const strokeWidth: number | ExpressionSpecification = isFacilities
          ? ["interpolate", ["linear"], ["zoom"], 9, 0.75, 13, 1.3]
          : isFloodEvents && replayActive
            ? 1.6
            : 1.2;
        const facilityFilter = isFacilities
          ? buildFacilityMapLibreFilter(facilityCategories, facilityWithinRegionOnly)
          : undefined;
        const floodReplayFilter = isFloodEvents
          ? buildFloodEventReplayFilter(replayActive, replayMonth, replayMode)
          : undefined;
        const activePointFilter = facilityFilter ?? floodReplayFilter ?? undefined;

        if (!map.getLayer(circleLayerId)) {
          map.addLayer({
            id: circleLayerId,
            type: "circle",
            source: sourceId,
            ...(activePointFilter ? { filter: activePointFilter } : {}),
            ...(isFacilities
              ? { layout: { "circle-sort-key": buildFacilitySortKeyExpression() } }
              : {}),
            paint: {
              "circle-radius": radius,
              "circle-color": colorExpr,
              "circle-opacity": opacity,
              "circle-stroke-width": strokeWidth,
              "circle-stroke-color": "#FFFFFF",
            },
          });
        } else {
          map.setLayoutProperty(circleLayerId, "visibility", "visible");
          map.setPaintProperty(circleLayerId, "circle-opacity", opacity);
          if (isFloodEvents) {
            map.setPaintProperty(circleLayerId, "circle-radius", radius);
            map.setPaintProperty(circleLayerId, "circle-stroke-width", strokeWidth);
            map.setFilter(circleLayerId, floodReplayFilter ?? null);
          } else if (facilityFilter) {
            map.setFilter(circleLayerId, facilityFilter);
          }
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
          if (!map.getLayer(villageFillId)) {
            map.addLayer({
              id: villageFillId,
              type: "fill",
              source: villageSourceId,
              minzoom: 10.0,
              paint: {
                "fill-color": "#64748B",
                "fill-opacity": 0.01,
              },
            });
          } else {
            map.setLayoutProperty(villageFillId, "visibility", "visible");
          }
          if (!map.getLayer(villageLineId)) {
            map.addLayer({
              id: villageLineId,
              type: "line",
              source: villageSourceId,
              minzoom: 10.0,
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

      // Outer regency border (#0F172A) drawn on top of district borders so all 3 legend tiers match
      const regencyEndpoint =
        typeof layer.source_config.regency_endpoint === "string"
          ? layer.source_config.regency_endpoint
          : layer.slug === "karawang-admin-boundaries"
            ? "/api/v1/areas?level=regency&format=geojson"
            : null;
      if (regencyEndpoint) {
        const regencyCacheKey = `${layer.slug}__regency`;
        let rfc = geojsonCacheRef.current[regencyCacheKey];
        if (!rfc) {
          pendingGeojsonRef.current += 1;
          setIsMapIdle(false);
          try {
            const rResp = await fetch(regencyEndpoint, { credentials: "same-origin" });
            if (rResp.ok) {
              rfc = (await rResp.json()) as GeoJsonPayload;
              if (!cancelled) {
                geojsonCacheRef.current[regencyCacheKey] = rfc;
              }
            }
          } catch {
            // Optional enhancement; ignore transient fetch failure.
          } finally {
            pendingGeojsonRef.current = Math.max(0, pendingGeojsonRef.current - 1);
          }
        }
        if (rfc && !cancelled && mapRef.current && styleReadyRef.current) {
          if (!map.getSource(regencySourceId)) {
            map.addSource(regencySourceId, { type: "geojson", data: rfc });
          }
          if (!map.getLayer(regencyLineId)) {
            map.addLayer({
              id: regencyLineId,
              type: "line",
              source: regencySourceId,
              paint: {
                "line-color": "#0F172A",
                "line-width": 2.4,
                "line-opacity": Math.min(1, opacity),
              },
            });
          } else {
            map.setLayoutProperty(regencyLineId, "visibility", "visible");
            map.setPaintProperty(regencyLineId, "line-opacity", Math.min(1, opacity));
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
  }, [
    layers,
    visibleLayers,
    layerOpacities,
    facilityCategories,
    facilityWithinRegionOnly,
    replayActive,
    replayMonth,
    replayMode,
    layerDataRevisions,
    styleRevision,
    region,
    is3dMode,
    setLayerLoadError,
  ]);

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
