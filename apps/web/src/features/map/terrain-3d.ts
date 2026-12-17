import type { LayerSpecification, Map as MapLibreMap, StyleSpecification } from "maplibre-gl";

export const TERRAIN_DEM_SOURCE_ID = "fip-terrain-dem-src";
export const TERRAIN_HILLSHADE_SOURCE_ID = "fip-terrain-hillshade-src";
export const TERRAIN_HILLSHADE_LAYER_ID = "fip-terrain-hillshade";
export const BUILDINGS_3D_LAYER_ID = "fip-3d-buildings-extrusion";

export const OPEN_BUILDINGS_LAYER_SLUG = "karawang-buildings-openbuildings";
export const OPEN_BUILDINGS_DEFAULT_HEIGHT_M = 4.5;
export const BASEMAP_BUILDINGS_DEFAULT_HEIGHT_M = 4;

export const DEFAULT_KARAWANG_BBOX: [number, number, number, number] = [
  107.08, -6.6, 107.65, -5.93,
];
export const DEFAULT_CITARUM_BBOX: [number, number, number, number] = [
  106.95, -7.25, 107.95, -5.85,
];

export type CameraFocusPresetId = "karawang" | "citarum" | "pesisir_utara" | "koridor_citarum";

export interface CameraPresetDefinition {
  id: CameraFocusPresetId;
  label: string;
  shortLabel: string;
  description: string;
  bbox: [number, number, number, number];
  pitch3d: number;
  bearing3d: number;
  usesRegionBbox?: "default" | "hydro";
}

export const CAMERA_FOCUS_PRESETS: readonly CameraPresetDefinition[] = [
  {
    id: "karawang",
    label: "Kabupaten Karawang (wilayah administratif)",
    shortLabel: "Karawang",
    description: "Cakupan seluruh Kabupaten Karawang (30 kecamatan, 309 desa)",
    bbox: DEFAULT_KARAWANG_BBOX,
    pitch3d: 50,
    bearing3d: -16,
    usesRegionBbox: "default",
  },
  {
    id: "citarum",
    label: "Seluruh DAS Citarum & DAS lokal",
    shortLabel: "DAS Citarum",
    description: "Cakupan hidrologis 10 sub-DAS (hulu–waduk–hilir–lokal)",
    bbox: DEFAULT_CITARUM_BBOX,
    pitch3d: 45,
    bearing3d: 0,
    usesRegionBbox: "hydro",
  },
  {
    id: "pesisir_utara",
    label: "Pesisir Utara Karawang (Muara Citarum – Cilamaya)",
    shortLabel: "Pesisir Utara",
    description: "Fokus dataran rendah pesisir & area tambak/rob",
    bbox: [107.08, -6.22, 107.62, -5.92],
    pitch3d: 54,
    bearing3d: 16,
  },
  {
    id: "koridor_citarum",
    label: "Koridor Citarum Hilir & Cibeet (Telukjambe – Walahar)",
    shortLabel: "Koridor Citarum",
    description: "Fokus pertemuan Citarum–Cibeet, Karangligar & Telukjambe",
    bbox: [107.18, -6.45, 107.42, -6.2],
    pitch3d: 56,
    bearing3d: -24,
  },
];

export function getCameraFocusPreset(id: string): CameraPresetDefinition | undefined {
  return CAMERA_FOCUS_PRESETS.find((preset) => preset.id === id);
}

export interface WebGl3dCapability {
  supported: boolean;
  prefer2d: boolean;
  reason: string | null;
  renderer: string | null;
}

export interface WebGlProbeInput {
  hasAnyContext: boolean;
  hasFastContext: boolean;
  renderer: string | null;
}

const SOFTWARE_RENDERER_PATTERN =
  /swiftshader|llvmpipe|softpipe|microsoft basic render|mesa offscreen|virtualbox|vmware/i;

function probeBrowserWebGl(): WebGlProbeInput | null {
  if (typeof document === "undefined") {
    return null;
  }
  const canvas = document.createElement("canvas");
  let fastCtx: WebGLRenderingContext | WebGL2RenderingContext | null = null;
  let anyCtx: WebGLRenderingContext | WebGL2RenderingContext | null = null;

  try {
    fastCtx =
      canvas.getContext("webgl2", { failIfMajorPerformanceCaveat: true }) ??
      canvas.getContext("webgl", { failIfMajorPerformanceCaveat: true });
  } catch {
    fastCtx = null;
  }

  anyCtx = fastCtx;
  if (!anyCtx) {
    try {
      anyCtx = canvas.getContext("webgl2") ?? canvas.getContext("webgl");
    } catch {
      anyCtx = null;
    }
  }

  let renderer: string | null = null;
  if (anyCtx) {
    try {
      const debugExt = anyCtx.getExtension("WEBGL_debug_renderer_info");
      if (debugExt) {
        const raw = anyCtx.getParameter(debugExt.UNMASKED_RENDERER_WEBGL);
        if (typeof raw === "string" && raw.trim()) {
          renderer = raw.trim();
        }
      }
    } catch {
      renderer = null;
    }
    try {
      anyCtx.getExtension("WEBGL_lose_context")?.loseContext();
    } catch {
      // Ignore context cleanup errors.
    }
  }

  return {
    hasAnyContext: Boolean(anyCtx),
    hasFastContext: Boolean(fastCtx),
    renderer,
  };
}

/**
 * Evaluate whether the client browser supports smooth WebGL 3D terrain rendering.
 * Falls back conservatively to 2D on software renderers or performance caveats.
 */
export function assessWebGl3dCapability(probe?: WebGlProbeInput): WebGl3dCapability {
  const result = probe ?? probeBrowserWebGl();
  if (!result) {
    return { supported: true, prefer2d: false, reason: null, renderer: null };
  }

  if (!result.hasAnyContext) {
    return {
      supported: false,
      prefer2d: true,
      reason: "WebGL tidak tersedia di browser ini. Mode 3D dinonaktifkan.",
      renderer: null,
    };
  }

  if (result.renderer && SOFTWARE_RENDERER_PATTERN.test(result.renderer)) {
    return {
      supported: true,
      prefer2d: true,
      reason: `Performa WebGL terbatas (renderer perangkat lunak: ${result.renderer}). Peta diarahkan ke mode 2D agar tetap responsif.`,
      renderer: result.renderer,
    };
  }

  if (!result.hasFastContext) {
    return {
      supported: true,
      prefer2d: true,
      reason:
        "Browser melaporkan akselerasi WebGL terbatas (major performance caveat). Mode 2D dipilih otomatis demi stabilitas.",
      renderer: result.renderer,
    };
  }

  return {
    supported: true,
    prefer2d: false,
    reason: null,
    renderer: result.renderer,
  };
}

export function prefersReducedMotion(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
    return false;
  }
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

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
    thematicBuildingsActive?: boolean;
  },
): void {
  const { is3dMode, show3dBuildings, thematicBuildingsActive = false } = opts;
  const targetOpacity = thematicBuildingsActive ? 0.25 : 0.78;

  if (!is3dMode || !show3dBuildings) {
    if (map.getLayer(BUILDINGS_3D_LAYER_ID)) {
      map.setLayoutProperty(BUILDINGS_3D_LAYER_ID, "visibility", "none");
    }
    return;
  }

  if (map.getLayer(BUILDINGS_3D_LAYER_ID)) {
    map.setLayoutProperty(BUILDINGS_3D_LAYER_ID, "visibility", "visible");
    map.setPaintProperty(BUILDINGS_3D_LAYER_ID, "fill-extrusion-opacity", targetOpacity);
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
        "fill-extrusion-opacity": targetOpacity,
        "fill-extrusion-vertical-gradient": true,
      },
    },
    beforeLabelId,
  );
}
