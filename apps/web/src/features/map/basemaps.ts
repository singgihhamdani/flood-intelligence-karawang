import type { StyleSpecification } from "maplibre-gl";

import type { BasemapId } from "@/stores/map-store";

export interface BasemapOption {
  id: BasemapId;
  label: string;
  description: string;
  attribution: string;
  style: string | StyleSpecification;
}

const OSM_RASTER_STYLE: StyleSpecification = {
  version: 8,
  sources: {
    "osm-tiles": {
      type: "raster",
      tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
      tileSize: 256,
      attribution: "© OpenStreetMap contributors",
    },
  },
  layers: [
    {
      id: "osm-raster-layer",
      type: "raster",
      source: "osm-tiles",
      minzoom: 0,
      maxzoom: 19,
    },
  ],
};

/**
 * Keyless basemap definitions complying with ADR-015 (zero API keys in frontend).
 */
export const BASEMAP_OPTIONS: readonly BasemapOption[] = [
  {
    id: "openfreemap-positron",
    label: "Positron (Terang)",
    description: "Peta vektor terang netral untuk analisis tematik (OpenFreeMap, tanpa API key).",
    attribution: "© OpenFreeMap · © OpenMapTiles · © OpenStreetMap contributors",
    style: "https://tiles.openfreemap.org/styles/positron",
  },
  {
    id: "openfreemap-bright",
    label: "Bright (Detail)",
    description: "Peta vektor jalan & toponimi lengkap (OpenFreeMap, tanpa API key).",
    attribution: "© OpenFreeMap · © OpenMapTiles · © OpenStreetMap contributors",
    style: "https://tiles.openfreemap.org/styles/bright",
  },
  {
    id: "osm-raster",
    label: "OSM Standar (Raster)",
    description: "Peta raster OpenStreetMap sebagai cadangan tanpa API key.",
    attribution: "© OpenStreetMap contributors",
    style: OSM_RASTER_STYLE,
  },
];

export function getBasemapOption(id: BasemapId): BasemapOption {
  return BASEMAP_OPTIONS.find((item) => item.id === id) ?? BASEMAP_OPTIONS[0]!;
}
