import { describe, expect, it } from "vitest";
import type { StyleSpecification } from "maplibre-gl";

import {
  findBasemapBuildingTarget,
  findFirstSymbolLayerId,
  findHillshadeInsertBeforeId,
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
});
