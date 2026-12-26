import { describe, expect, it } from "vitest";

import {
  formatDepthMeters,
  formatEngineLabel,
  getCalibrationBadgeMeta,
  resolveScenarioTileLayer,
} from "@/features/scenarios/scenario-helpers";
import type { ScenarioDetailData } from "@/lib/api/types";

const MOCK_SCENARIO: ScenarioDetailData = {
  id: "11111111-1111-1111-1111-111111111111",
  slug: "karawang-sfincs-feb2023-pilot",
  title: "Pilot SFINCS Karawang",
  description: null,
  engine_type: "sfincs",
  engine_version: "v2.5.0",
  scenario_category: "exploratory_prototype",
  calibration_status: "uncalibrated",
  is_operational: false,
  grid_resolution_m: 100,
  crs_epsg: 32748,
  vertical_datum: "EGM2008",
  simulation_start: "2023-02-23T00:00:00Z",
  simulation_end: "2023-02-27T00:00:00Z",
  timestep_seconds: 21600,
  frame_count: 2,
  summary_stats: { max_depth_m: 1.85 },
  boundary_conditions: {},
  validation_metrics: {},
  assumptions: "Asumsi pilot.",
  limitations: "Belum terkalibrasi.",
  disclaimer: "Non-operasional.",
  max_depth_asset_id: "22222222-2222-2222-2222-222222222222",
  max_depth_tile_url: "/tiles/assets/depth-max/tiles/WebMercatorQuad/{z}/{x}/{y}.png",
  max_velocity_asset_id: "33333333-3333-3333-3333-333333333333",
  max_velocity_tile_url: "/tiles/assets/vel-max/tiles/WebMercatorQuad/{z}/{x}/{y}.png",
  bbox_wgs84: [107.05, -6.58, 107.65, -5.94],
  prototype_source: true,
  is_current: true,
  created_at: "2026-12-26T14:00:00Z",
  frames: [
    {
      frame_index: 0,
      step_time: "2023-02-23T00:00:00Z",
      offset_hours: 0,
      depth_asset_id: "44444444-4444-4444-4444-444444444444",
      depth_tile_url: "/tiles/assets/frame-0/tiles/WebMercatorQuad/{z}/{x}/{y}.png",
      velocity_asset_id: null,
      velocity_tile_url: null,
      inundated_area_ha: 120.5,
      max_depth_m: 0.45,
    },
    {
      frame_index: 1,
      step_time: "2023-02-23T06:00:00Z",
      offset_hours: 6,
      depth_asset_id: "55555555-5555-5555-5555-555555555555",
      depth_tile_url: "/tiles/assets/frame-1/tiles/WebMercatorQuad/{z}/{x}/{y}.png",
      velocity_asset_id: null,
      velocity_tile_url: null,
      inundated_area_ha: 340.0,
      max_depth_m: 0.92,
    },
  ],
  village_impacts: [],
  terrain_tile_url: "/tiles/assets/fabdem/terrain/{z}/{x}/{y}.png",
  terrain_source_note: "FABDEM V1-2",
};

describe("scenario-helpers", () => {
  it("formats engine labels and calibration badges honestly", () => {
    expect(formatEngineLabel("sfincs")).toBe("Deltares SFINCS");
    expect(formatEngineLabel("hec_ras_2d")).toBe("HEC-RAS 2D");
    expect(formatDepthMeters(1.25)).toBe("1,25 m");

    const uncal = getCalibrationBadgeMeta("uncalibrated", false);
    expect(uncal.label).toContain("Belum Terkalibrasi");

    const cal = getCalibrationBadgeMeta("calibrated_validated", true);
    expect(cal.label).toContain("Terkalibrasi");
  });

  it("resolves max depth, max velocity, and frame fallback cleanly", () => {
    const maxDepth = resolveScenarioTileLayer(MOCK_SCENARIO, "max", 0, "depth");
    expect(maxDepth.tileUrl).toBe(MOCK_SCENARIO.max_depth_tile_url);
    expect(maxDepth.effectiveVariable).toBe("depth");

    const maxVel = resolveScenarioTileLayer(MOCK_SCENARIO, "max", 0, "velocity");
    expect(maxVel.tileUrl).toBe(MOCK_SCENARIO.max_velocity_tile_url);
    expect(maxVel.effectiveVariable).toBe("velocity");

    const frameDepth = resolveScenarioTileLayer(MOCK_SCENARIO, "frame", 1, "depth");
    expect(frameDepth.tileUrl).toBe(MOCK_SCENARIO.frames[1]!.depth_tile_url);
    expect(frameDepth.fallbackNotice).toBeNull();

    // Frame has no velocity raster -> falls back honestly to depth with notice
    const frameVel = resolveScenarioTileLayer(MOCK_SCENARIO, "frame", 1, "velocity");
    expect(frameVel.tileUrl).toBe(MOCK_SCENARIO.frames[1]!.depth_tile_url);
    expect(frameVel.effectiveVariable).toBe("depth");
    expect(frameVel.fallbackNotice).toBeTruthy();
  });
});
