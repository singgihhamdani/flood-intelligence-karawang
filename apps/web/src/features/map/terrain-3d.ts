import type { LayerSpecification, Map as MapLibreMap, StyleSpecification } from "maplibre-gl";

export const TERRAIN_DEM_SOURCE_ID = "fip-terrain-dem-src";
export const TERRAIN_HILLSHADE_SOURCE_ID = "fip-terrain-hillshade-src";
export const TERRAIN_HILLSHADE_LAYER_ID = "fip-terrain-hillshade";
export const BUILDINGS_3D_LAYER_ID = "fip-3d-buildings-extrusion";

export interface BasemapBuildingTarget {
  sourceId: string;
  sourceLayer: string;
}

/**
 * Inspect a MapLibre style specification to locate the vector source backing
 * basemap buildings (e.g. OpenFreeMap `openmaptiles` / `building`).
 * Returns null for raster-only basemaps such as OSM Raster.
 */
export function findBasemapBuildingTarget(
  style: Pick<StyleSpecification, "sources" | "layers"> | undefined,
): BasemapBuildingTarget | null {
  if (!style?.layers || !style.sources) {
    return null;
  }
  for (const layer of style.layers) {
    if (
      "source" in layer &&
      "source-layer" in layer &&
      typeof layer.source === "string" &&
      layer["source-layer"] === "building"
    ) {
      const src = style.sources[layer.source];
      if (src && src.type === "vector") {
        return {
          sourceId: layer.source,
          sourceLayer: "building",
        };
      }
    }
  }
  return null;
}

/**
 * Find the first basemap text-label symbol layer so 3D buildings and terrain hillshade
 * insert cleanly underneath map labels while remaining legible.
 */
export function findFirstSymbolLayerId(
  style: Pick<StyleSpecification, "layers"> | undefined,
): string | undefined {
  if (!style?.layers) {
    return undefined;
  }
  for (const layer of style.layers) {
    if (layer.type === "symbol" && layer.layout && "text-field" in layer.layout) {
      return layer.id;
    }
  }
  return undefined;
}

/**
 * Find the first basemap vector line/symbol/waterway layer so subtle terrain hillshade
 * drapes over the ground fills without washing out roads, rivers, or place labels.
 */
export function findHillshadeInsertBeforeId(
  style: Pick<StyleSpecification, "layers"> | undefined,
): string | undefined {
  if (!style?.layers) {
    return undefined;
  }
  const preferredOrder = (layer: LayerSpecification): boolean => {
    if (layer.id.startsWith("fip-")) {
      return true;
    }
    if (layer.type === "line" && (layer.id.includes("road") || layer.id.includes("water"))) {
      return true;
    }
    return layer.type === "symbol";
  };
  const match = style.layers.find(preferredOrder);
  return match?.id ?? findFirstSymbolLayerId(style);
}

/**
 * Resolve relative `/tiles/...` URLs to absolute URLs for MapLibre WebWorker fetches.
 */
export function resolveAbsoluteTileUrl(tileUrlTemplate: string): string {
  if (typeof window !== "undefined" && tileUrlTemplate.startsWith("/")) {
    return `${window.location.origin}${tileUrlTemplate}`;
  }
  return tileUrlTemplate;
}

/**
 * Synchronize MapLibre 3D Terrain (Terrarium DEM COG) + dynamic WebGL hillshade shading.
 * Uses a dedicated hillshade raster-dem source pointing to the same browser-cached TiTiler
 * URL so MapLibre avoids shared-source texture contention warnings.
 */
export function sync3dTerrainAndHillshade(
  map: MapLibreMap,
  opts: {
    is3dMode: boolean;
    terrainTileUrl: string | null;
    terrainExaggeration: number;
    staticHillshadeActive: boolean;
  },
): void {
  const { is3dMode, terrainTileUrl, terrainExaggeration, staticHillshadeActive } = opts;

  if (!is3dMode || !terrainTileUrl) {
    map.setTerrain(null);
    if (map.getLayer(TERRAIN_HILLSHADE_LAYER_ID)) {
      map.setLayoutProperty(TERRAIN_HILLSHADE_LAYER_ID, "visibility", "none");
    }
    return;
  }

  const absoluteUrl = resolveAbsoluteTileUrl(terrainTileUrl);

  if (!map.getSource(TERRAIN_DEM_SOURCE_ID)) {
    map.addSource(TERRAIN_DEM_SOURCE_ID, {
      type: "raster-dem",
      tiles: [absoluteUrl],
      tileSize: 256,
      encoding: "terrarium",
      maxzoom: 13,
    });
  }

  map.setTerrain({
    source: TERRAIN_DEM_SOURCE_ID,
    exaggeration: terrainExaggeration,
  });

  // Avoid double-darkening if user explicitly turned on the static GLO-30 hillshade COG overlay.
  if (staticHillshadeActive) {
    if (map.getLayer(TERRAIN_HILLSHADE_LAYER_ID)) {
      map.setLayoutProperty(TERRAIN_HILLSHADE_LAYER_ID, "visibility", "none");
    }
    return;
  }

  if (!map.getSource(TERRAIN_HILLSHADE_SOURCE_ID)) {
    map.addSource(TERRAIN_HILLSHADE_SOURCE_ID, {
      type: "raster-dem",
      tiles: [absoluteUrl],
      tileSize: 256,
      encoding: "terrarium",
      maxzoom: 13,
    });
  }

  const shadeStrength = Math.min(0.55, Math.max(0.28, 0.24 + terrainExaggeration * 0.1));

  if (!map.getLayer(TERRAIN_HILLSHADE_LAYER_ID)) {
    const beforeId = findHillshadeInsertBeforeId(map.getStyle());
    map.addLayer(
      {
        id: TERRAIN_HILLSHADE_LAYER_ID,
        type: "hillshade",
        source: TERRAIN_HILLSHADE_SOURCE_ID,
        paint: {
          "hillshade-exaggeration": shadeStrength,
          "hillshade-illumination-direction": 315,
          "hillshade-shadow-color": "#334155",
          "hillshade-highlight-color": "#FFFFFF",
          "hillshade-accent-color": "#475569",
        },
      },
      beforeId,
    );
  } else {
    map.setLayoutProperty(TERRAIN_HILLSHADE_LAYER_ID, "visibility", "visible");
    map.setPaintProperty(TERRAIN_HILLSHADE_LAYER_ID, "hillshade-exaggeration", shadeStrength);
  }
}

/**
 * Synchronize 3D building extrusions (`fill-extrusion`) from the active vector basemap
 * (OpenFreeMap/OpenMapTiles) when 3D mode is active and zoomed in (Z >= 14.5).
 */
export function sync3dBasemapBuildings(
  map: MapLibreMap,
  opts: {
    is3dMode: boolean;
    show3dBuildings: boolean;
  },
): void {
  const { is3dMode, show3dBuildings } = opts;

  if (!is3dMode || !show3dBuildings) {
    if (map.getLayer(BUILDINGS_3D_LAYER_ID)) {
      map.setLayoutProperty(BUILDINGS_3D_LAYER_ID, "visibility", "none");
    }
    return;
  }

  if (map.getLayer(BUILDINGS_3D_LAYER_ID)) {
    map.setLayoutProperty(BUILDINGS_3D_LAYER_ID, "visibility", "visible");
    return;
  }

  const style = map.getStyle();
  const target = findBasemapBuildingTarget(style);
  if (!target) {
    return;
  }

  const beforeLabelId = findFirstSymbolLayerId(style);
  map.addLayer(
    {
      id: BUILDINGS_3D_LAYER_ID,
      type: "fill-extrusion",
      source: target.sourceId,
      "source-layer": target.sourceLayer,
      minzoom: 14.5,
      filter: ["!=", ["get", "hide_3d"], true],
      paint: {
        "fill-extrusion-color": [
          "interpolate",
          ["linear"],
          ["coalesce", ["get", "render_height"], 4],
          0,
          "#CBD5E1",
          12,
          "#94A3B8",
          35,
          "#64748B",
          80,
          "#3B82F6",
        ],
        "fill-extrusion-height": [
          "interpolate",
          ["linear"],
          ["zoom"],
          14.5,
          0,
          15.05,
          ["coalesce", ["get", "render_height"], 4],
        ],
        "fill-extrusion-base": [
          "interpolate",
          ["linear"],
          ["zoom"],
          14.5,
          0,
          15.05,
          ["coalesce", ["get", "render_min_height"], 0],
        ],
        "fill-extrusion-opacity": 0.78,
        "fill-extrusion-vertical-gradient": true,
      },
    },
    beforeLabelId,
  );
}
