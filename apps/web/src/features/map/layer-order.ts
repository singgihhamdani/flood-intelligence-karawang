import type { MapLayer } from "@/lib/api/types";

export type OverlayTier = "raster" | "polygon" | "line" | "point";

const TIER_Z_RANK: Record<OverlayTier, number> = {
  raster: 0,
  polygon: 1,
  line: 2,
  point: 3,
};

export function getLayerOverlayTier(layer: MapLayer): OverlayTier {
  if (layer.layer_type === "raster_tiles" || layer.layer_type === "gee_tiles") {
    return "raster";
  }
  const geomType =
    typeof layer.source_config.geometry_type === "string"
      ? layer.source_config.geometry_type
      : "polygon";
  if (geomType === "point") {
    return "point";
  }
  if (geomType === "line") {
    return "line";
  }
  return "polygon";
}

/**
 * Returns MapLibre layer IDs associated with a MapLayer in bottom-to-top draw order.
 */
export function getMapLibreLayerIds(layer: MapLayer): string[] {
  const tier = getLayerOverlayTier(layer);
  if (tier === "raster") {
    return [`fip-raster-${layer.slug}`];
  }
  if (layer.layer_type === "vector_tiles") {
    return [
      `fip-mvt-fill-${layer.slug}`,
      `fip-mvt-line-${layer.slug}`,
      `fip-mvt-extrusion-${layer.slug}`,
    ];
  }
  if (tier === "point") {
    return [`fip-circle-${layer.slug}`];
  }
  if (tier === "line") {
    return [`fip-line-${layer.slug}`];
  }
  const ids = [`fip-fill-${layer.slug}`];
  if (typeof layer.source_config.village_endpoint === "string") {
    ids.push(`fip-fill-${layer.slug}-villages`);
    ids.push(`fip-line-${layer.slug}-villages`);
  }
  ids.push(`fip-line-${layer.slug}`);
  if (
    typeof layer.source_config.regency_endpoint === "string" ||
    layer.slug === "karawang-admin-boundaries"
  ) {
    ids.push(`fip-line-${layer.slug}-regency`);
  }
  return ids;
}

/**
 * Primary interactive MapLibre layer ID used for click/hover feature inspection.
 */
export function getInteractiveLayerId(layer: MapLayer): string | null {
  const tier = getLayerOverlayTier(layer);
  if (tier === "raster") {
    return null;
  }
  if (layer.layer_type === "vector_tiles") {
    return `fip-mvt-fill-${layer.slug}`;
  }
  if (tier === "point") {
    return `fip-circle-${layer.slug}`;
  }
  if (tier === "line") {
    return `fip-line-${layer.slug}`;
  }
  return `fip-fill-${layer.slug}`;
}

/**
 * Computes deterministic bottom-to-top MapLibre Z-order across all overlays:
 * Raster COG -> Polygon -> Line -> Point (ordered by sort_order within each tier).
 */
export function computeCanonicalZOrder(layers: MapLayer[]): string[] {
  const ordered = [...layers].sort((a, b) => {
    const tierDiff = TIER_Z_RANK[getLayerOverlayTier(a)] - TIER_Z_RANK[getLayerOverlayTier(b)];
    if (tierDiff !== 0) {
      return tierDiff;
    }
    if (a.sort_order !== b.sort_order) {
      return a.sort_order - b.sort_order;
    }
    return a.slug.localeCompare(b.slug);
  });

  const ids: string[] = [];
  for (const layer of ordered) {
    ids.push(...getMapLibreLayerIds(layer));
  }
  return ids;
}

export interface InteractiveLayerTarget {
  mapLayerId: string;
  layer: MapLayer;
  tier: OverlayTier;
}

/**
 * Computes deterministic topmost-first hit-test priority for click/hover inspection:
 * Point -> Line -> Polygon (only currently visible available/stale vector layers).
 */
export function computeHitTestPriority(
  layers: MapLayer[],
  visibleLayers: Record<string, boolean>,
): InteractiveLayerTarget[] {
  const visibleVectors = layers.filter((layer) => {
    if (layer.status !== "available" && layer.status !== "stale") {
      return false;
    }
    if (!visibleLayers[layer.slug]) {
      return false;
    }
    return getLayerOverlayTier(layer) !== "raster";
  });

  visibleVectors.sort((a, b) => {
    // Higher tier rank = inspected first (Point > Line > Polygon)
    const tierDiff = TIER_Z_RANK[getLayerOverlayTier(b)] - TIER_Z_RANK[getLayerOverlayTier(a)];
    if (tierDiff !== 0) {
      return tierDiff;
    }
    // Within same tier, higher sort_order sits on top -> inspected first
    if (a.sort_order !== b.sort_order) {
      return b.sort_order - a.sort_order;
    }
    return b.slug.localeCompare(a.slug);
  });

  const targets: InteractiveLayerTarget[] = [];
  for (const layer of visibleVectors) {
    const mapLayerId = getInteractiveLayerId(layer);
    if (mapLayerId) {
      targets.push({
        mapLayerId,
        layer,
        tier: getLayerOverlayTier(layer),
      });
    }
  }
  return targets;
}
