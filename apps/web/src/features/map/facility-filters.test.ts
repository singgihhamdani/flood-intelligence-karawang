import { describe, expect, it } from "vitest";

import {
  ALL_FACILITY_CATEGORIES_ENABLED,
  DEFAULT_FACILITY_CATEGORIES,
  buildFacilityMapLibreFilter,
  getAllowedFacilityTypes,
} from "./facility-filters";

describe("facility-filters", () => {
  it("excludes dense school points by default while keeping emergency, health, and evacuation enabled", () => {
    const allowed = getAllowedFacilityTypes(DEFAULT_FACILITY_CATEGORIES);
    expect(allowed).toContain("hospital");
    expect(allowed).toContain("puskesmas");
    expect(allowed).toContain("fire_station");
    expect(allowed).toContain("evacuation_site");
    expect(allowed).not.toContain("school");
  });

  it("combines in_admin_region clipping with selected facility types when withinRegionOnly is true", () => {
    const expr = buildFacilityMapLibreFilter(ALL_FACILITY_CATEGORIES_ENABLED, true) as unknown[];
    expect(expr[0]).toBe("all");
    expect(expr[1]).toEqual(["==", ["get", "in_admin_region"], true]);
  });

  it("returns an empty-match sentinel filter when all categories are unchecked", () => {
    const none = { health: false, emergency_gov: false, evacuation: false, school: false };
    expect(buildFacilityMapLibreFilter(none, true)).toEqual([
      "==",
      ["get", "facility_type"],
      "__none__",
    ]);
  });
});
