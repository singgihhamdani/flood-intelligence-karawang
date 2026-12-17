import { describe, expect, it } from "vitest";
import type { StyleSpecification } from "maplibre-gl";

import {
  CAMERA_FOCUS_PRESETS,
  assessWebGl3dCapability,
  findBasemapBuildingTarget,
  findFirstSymbolLayerId,
  findHillshadeInsertBeforeId,
  getCameraFocusPreset,
} from "./terrain-3d";

const OPENFREEMAP_SAMPLE: Pick<StyleSpecification, "sources" | "layers"> = {
  sources: {
    openmaptiles: {
      type: "vector",
      url: "https://tiles.openfreemap.org/planet",
    },
  },
  layers: [
    { id: "background", type: "background" },
    { id: "landcover", type: "fill", source: "openmaptiles", "source-layer": "landcover" },
    { id: "waterway", type: "line", source: "openmaptiles", "source-layer": "waterway" },
    { id: "building", type: "fill", source: "openmaptiles", "source-layer": "building" },
    { id: "road_major", type: "line", source: "openmaptiles", "source-layer": "transportation" },
    {
      id: "waterway_line_label",
      type: "symbol",
      source: "openmaptiles",
      "source-layer": "waterway",
      layout: { "text-field": "{name}" },
    },
  ],
};

const OSM_RASTER_SAMPLE: Pick<StyleSpecification, "sources" | "layers"> = {
  sources: {
    "osm-tiles": {
      type: "raster",
      tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
    },
  },
  layers: [{ id: "osm-raster-layer", type: "raster", source: "osm-tiles" }],
};

describe("terrain-3d style helpers", () => {
  it("detects openmaptiles building source on OpenFreeMap vector styles", () => {
    expect(findBasemapBuildingTarget(OPENFREEMAP_SAMPLE)).toEqual({
      sourceId: "openmaptiles",
      sourceLayer: "building",
    });
  });

  it("returns null for raster-only basemaps without vector buildings", () => {
    expect(findBasemapBuildingTarget(OSM_RASTER_SAMPLE)).toBeNull();
  });

  it("finds the first symbol text label layer and appropriate hillshade anchor", () => {
    expect(findFirstSymbolLayerId(OPENFREEMAP_SAMPLE)).toBe("waterway_line_label");
    expect(findHillshadeInsertBeforeId(OPENFREEMAP_SAMPLE)).toBe("waterway");
    expect(findFirstSymbolLayerId(OSM_RASTER_SAMPLE)).toBeUndefined();
  });

  it("exposes Karawang, Citarum, Pesisir Utara, and Koridor Citarum camera presets", () => {
    expect(CAMERA_FOCUS_PRESETS.map((p) => p.id)).toEqual([
      "karawang",
      "citarum",
      "pesisir_utara",
      "koridor_citarum",
    ]);
    const coast = getCameraFocusPreset("pesisir_utara");
    expect(coast?.pitch3d).toBeGreaterThan(40);
    expect(coast?.bbox[0]).toBeLessThan(coast?.bbox[2] ?? 0);
    const corridor = getCameraFocusPreset("koridor_citarum");
    expect(corridor?.bearing3d).toBeLessThan(0);
  });

  it("recommends 2D fallback on missing WebGL, software renderers, or performance caveats", () => {
    expect(
      assessWebGl3dCapability({ hasAnyContext: false, hasFastContext: false, renderer: null }),
    ).toMatchObject({ supported: false, prefer2d: true });

    expect(
      assessWebGl3dCapability({
        hasAnyContext: true,
        hasFastContext: true,
        renderer: "ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device))",
      }),
    ).toMatchObject({ supported: true, prefer2d: true });

    expect(
      assessWebGl3dCapability({
        hasAnyContext: true,
        hasFastContext: false,
        renderer: "Intel UHD Graphics",
      }),
    ).toMatchObject({ supported: true, prefer2d: true });

    expect(
      assessWebGl3dCapability({
        hasAnyContext: true,
        hasFastContext: true,
        renderer: "ANGLE (NVIDIA GeForce RTX 3060)",
      }),
    ).toEqual({
      supported: true,
      prefer2d: false,
      reason: null,
      renderer: "ANGLE (NVIDIA GeForce RTX 3060)",
    });
  });
});
