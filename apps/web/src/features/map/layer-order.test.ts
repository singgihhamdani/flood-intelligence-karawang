import { describe, expect, it } from "vitest";

import { computeCanonicalZOrder, computeHitTestPriority } from "@/features/map/layer-order";
import type { MapLayer } from "@/lib/api/types";

function makeLayer(overrides: Partial<MapLayer> & Pick<MapLayer, "slug">): MapLayer {
  return {
    id: overrides.slug,
    name: overrides.slug,
    group_code: "administrative",
    layer_type: "geojson",
    status: "available",
    data_origin: "reported",
    prototype_source: true,
    is_demo: false,
    visibility: "internal",
    source_provider: "Test",
    source_reference: null,
    resolution_note: "Test",
    period_note: "Statis",
    updated_at: null,
    license: "CC",
    limitations: "None",
    unavailable_reason: null,
    default_visible: false,
    default_opacity: 0.8,
    is_temporal: false,
    min_zoom: 0,
    max_zoom: 20,
    sort_order: 10,
    source_config: {},
    style: {},
    legend: { title: "Test", items: [] },
    ...overrides,
  };
}

describe("MapLibre overlay Z-order and hit-test priority", () => {
  const facilities = makeLayer({
    slug: "facilities",
    sort_order: 81,
    source_config: { geometry_type: "point" },
  });
  const rivers = makeLayer({
    slug: "rivers",
    sort_order: 21,
    source_config: { geometry_type: "line" },
  });
  const hydro = makeLayer({
    slug: "hydro",
    sort_order: 20,
    source_config: { geometry_type: "polygon" },
  });
  const admin = makeLayer({
    slug: "admin",
    sort_order: 10,
    source_config: { geometry_type: "polygon", village_endpoint: "/api/v1/areas?level=village" },
  });
  const dem = makeLayer({
    slug: "dem",
    layer_type: "raster_tiles",
    sort_order: 30,
  });

  it("always orders overlays bottom-to-top as Raster -> Polygon -> Line -> Point", () => {
    // Deliberately pass scrambled input order
    const zOrder = computeCanonicalZOrder([facilities, dem, rivers, hydro, admin]);
    expect(zOrder).toEqual([
      "fip-raster-dem",
      "fip-fill-admin",
      "fip-fill-admin-villages",
      "fip-line-admin-villages",
      "fip-line-admin",
      "fip-fill-hydro",
      "fip-line-hydro",
      "fip-line-rivers",
      "fip-circle-facilities",
    ]);
  });

  it("prioritizes Point -> Line -> Polygon for hit-testing and ignores rasters or hidden layers", () => {
    const visible = {
      dem: true,
      admin: true,
      hydro: true,
      rivers: true,
      facilities: true,
    };
    const targets = computeHitTestPriority([admin, dem, hydro, rivers, facilities], visible);
    expect(targets.map((t) => t.mapLayerId)).toEqual([
      "fip-circle-facilities",
      "fip-line-rivers",
      "fip-fill-hydro",
      "fip-fill-admin",
    ]);

    const onlyHiddenPoints = computeHitTestPriority([admin, rivers, facilities], {
      admin: true,
      rivers: true,
      facilities: false,
    });
    expect(onlyHiddenPoints.map((t) => t.mapLayerId)).toEqual([
      "fip-line-rivers",
      "fip-fill-admin",
    ]);
  });

  it("emits MVT fill, line, and 3D extrusion IDs for vector_tiles layers", () => {
    const buildingsMvt = makeLayer({
      slug: "karawang-buildings-openbuildings",
      layer_type: "vector_tiles",
      sort_order: 80,
      source_config: { geometry_type: "polygon", source_layer: "buildings" },
    });
    const zOrder = computeCanonicalZOrder([facilities, buildingsMvt, admin]);
    expect(zOrder).toEqual([
      "fip-fill-admin",
      "fip-fill-admin-villages",
      "fip-line-admin-villages",
      "fip-line-admin",
      "fip-mvt-fill-karawang-buildings-openbuildings",
      "fip-mvt-line-karawang-buildings-openbuildings",
      "fip-mvt-extrusion-karawang-buildings-openbuildings",
      "fip-circle-facilities",
    ]);
  });
});
