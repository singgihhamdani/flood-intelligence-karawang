import { beforeEach, describe, expect, it } from "vitest";

import type { MapLayer } from "@/lib/api/types";
import { useMapStore } from "./map-store";

function makeLayer(overrides: Partial<MapLayer>): MapLayer {
  return {
    id: "layer-1",
    slug: "sample-layer",
    name: "Sample Layer",
    group_code: "administrative",
    layer_type: "geojson",
    status: "unavailable",
    data_origin: "reported",
    prototype_source: true,
    is_demo: false,
    visibility: "internal",
    source_provider: "HDX",
    source_reference: "PD-01",
    resolution_note: "ADM4",
    period_note: "2025",
    updated_at: null,
    license: "CC BY-IGO",
    limitations: "Prototype",
    unavailable_reason: "Belum diimpor",
    default_visible: true,
    default_opacity: 0.8,
    is_temporal: false,
    min_zoom: 0,
    max_zoom: 20,
    sort_order: 1,
    source_config: {},
    style: {},
    legend: { title: "Legend", items: [] },
    ...overrides,
  };
}

describe("useMapStore", () => {
  beforeEach(() => {
    useMapStore.getState().resetState();
  });

  it("keeps unavailable layers hidden even if default_visible is true", () => {
    useMapStore.getState().syncFromRegistry([
      makeLayer({ slug: "unavail", status: "unavailable", default_visible: true }),
      makeLayer({
        slug: "avail",
        status: "available",
        default_visible: true,
        default_opacity: 0.6,
      }),
    ]);

    const state = useMapStore.getState();
    expect(state.visibleLayers["unavail"]).toBe(false);
    expect(state.visibleLayers["avail"]).toBe(true);
    expect(state.layerOpacities["avail"]).toBe(0.6);
  });

  it("toggles layers and clamps opacity between 0 and 1", () => {
    useMapStore.getState().toggleLayer("demo", true);
    expect(useMapStore.getState().visibleLayers["demo"]).toBe(true);

    useMapStore.getState().setLayerOpacity("demo", 1.5);
    expect(useMapStore.getState().layerOpacities["demo"]).toBe(1);

    useMapStore.getState().setLayerOpacity("demo", -0.2);
    expect(useMapStore.getState().layerOpacities["demo"]).toBe(0);
  });

  it("switches 2D/3D mode and clamps terrain exaggeration between 1 and 3", () => {
    useMapStore.getState().set3dMode(true);
    expect(useMapStore.getState().is3dMode).toBe(true);
    expect(useMapStore.getState().viewCommand?.pitch).toBeGreaterThan(0);

    useMapStore.getState().setTerrainExaggeration(5);
    expect(useMapStore.getState().terrainExaggeration).toBe(3);

    useMapStore.getState().setTerrainExaggeration(0.2);
    expect(useMapStore.getState().terrainExaggeration).toBe(1);

    expect(useMapStore.getState().show3dBuildings).toBe(true);
    useMapStore.getState().setShow3dBuildings(false);
    expect(useMapStore.getState().show3dBuildings).toBe(false);
  });

  it("keeps right panel closed by default and opens it on matching tab when selecting a layer or feature", () => {
    expect(useMapStore.getState().rightPanelOpen).toBe(false);
    useMapStore.getState().selectLayer("karawang-admin-boundaries");
    expect(useMapStore.getState().rightPanelOpen).toBe(true);
    expect(useMapStore.getState().rightPanelTab).toBe("metadata");

    useMapStore.getState().setInspectedFeature({
      layerSlug: "demo",
      layerName: "DEMO",
      properties: { id: 1 },
    });
    expect(useMapStore.getState().rightPanelTab).toBe("inspector");
  });

  it("falls back to 2D on weak WebGL and respects explicit user override", () => {
    useMapStore.getState().set3dMode(true);
    expect(useMapStore.getState().is3dMode).toBe(true);

    useMapStore.getState().setWebgl3dFallback({
      supported: true,
      reason: "SwiftShader terdeteksi",
    });
    expect(useMapStore.getState().is3dMode).toBe(false);
    expect(useMapStore.getState().webgl3dFallbackReason).toBe("SwiftShader terdeteksi");

    // Non-user deep-link request stays in 2D while fallback is active without override.
    useMapStore.getState().set3dMode(true);
    expect(useMapStore.getState().is3dMode).toBe(false);

    // Explicit user override enables 3D and hides banner.
    useMapStore.getState().allowWebgl3dOverride();
    expect(useMapStore.getState().is3dMode).toBe(true);
    expect(useMapStore.getState().webgl3dOverride).toBe(true);
    expect(useMapStore.getState().webgl3dBannerDismissed).toBe(true);

    // Unsupported WebGL blocks 3D completely.
    useMapStore.getState().setWebgl3dFallback({
      supported: false,
      reason: "Tidak ada WebGL",
      forceTo2d: true,
    });
    useMapStore.getState().allowWebgl3dOverride();
    expect(useMapStore.getState().is3dMode).toBe(false);
  });

  it("tracks and clears per-layer load errors", () => {
    useMapStore.getState().setLayerLoadError("rivers", "HTTP 500");
    expect(useMapStore.getState().layerLoadErrors["rivers"]).toBe("HTTP 500");
    useMapStore.getState().setLayerLoadError("rivers", null);
    expect(useMapStore.getState().layerLoadErrors["rivers"]).toBeUndefined();
  });

  it("manages critical facility category filters and Karawang boundary clipping", () => {
    expect(useMapStore.getState().facilityCategories.health).toBe(true);
    expect(useMapStore.getState().facilityCategories.school).toBe(false);
    expect(useMapStore.getState().facilityWithinRegionOnly).toBe(true);

    useMapStore.getState().toggleFacilityCategory("school");
    expect(useMapStore.getState().facilityCategories.school).toBe(true);

    useMapStore.getState().setAllFacilityCategories(false);
    expect(useMapStore.getState().facilityCategories.school).toBe(false);
    expect(useMapStore.getState().facilityCategories.health).toBe(true);

    useMapStore.getState().setFacilityWithinRegionOnly(false);
    expect(useMapStore.getState().facilityWithinRegionOnly).toBe(false);
  });

  it("manages facility create/move interaction modes and layer data revisions", () => {
    useMapStore.getState().startCreateFacility();
    expect(useMapStore.getState().mapInteractionMode).toEqual({
      kind: "create_facility",
      pickedLngLat: null,
    });
    expect(useMapStore.getState().rightPanelOpen).toBe(true);
    expect(useMapStore.getState().rightPanelTab).toBe("inspector");
    expect(useMapStore.getState().visibleLayers["karawang-critical-facilities-osm"]).toBe(true);

    useMapStore.getState().setPickedLngLat([107.3428, -6.33669]);
    expect(useMapStore.getState().mapInteractionMode).toEqual({
      kind: "create_facility",
      pickedLngLat: [107.3428, -6.33669],
    });

    useMapStore.getState().startMoveFacility("fac-1", [107.34, -6.33]);
    expect(useMapStore.getState().mapInteractionMode).toEqual({
      kind: "move_facility",
      facilityId: "fac-1",
      pickedLngLat: [107.34, -6.33],
    });
    useMapStore.getState().setPickedLngLat([107.35, -6.34]);
    expect(useMapStore.getState().mapInteractionMode).toEqual({
      kind: "move_facility",
      facilityId: "fac-1",
      pickedLngLat: [107.35, -6.34],
    });

    useMapStore.getState().cancelMapInteraction();
    expect(useMapStore.getState().mapInteractionMode).toEqual({ kind: "inspect" });

    useMapStore.getState().bumpLayerRevision("karawang-critical-facilities-osm");
    useMapStore.getState().bumpLayerRevision("karawang-critical-facilities-osm");
    expect(useMapStore.getState().layerDataRevisions["karawang-critical-facilities-osm"]).toBe(2);
  });
});
