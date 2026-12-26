import { describe, expect, it } from "vitest";

import {
  buildFloodEventReplayFilter,
  computeCumulativeReplaySummary,
  formatReplayMonthLong,
  formatReplayMonthShort,
} from "@/features/map/replay-filters";
import type { FloodReplayMonth } from "@/lib/api/types";

const SAMPLE_FRAMES: FloodReplayMonth[] = [
  {
    month: "2023-01",
    event_count: 10,
    verified_count: 10,
    precise_count: 0,
    affected_villages_count: 10,
    top_areas: ["Amansari"],
    max_depth_cm: null,
    avg_depth_cm: null,
    bbox: [107.2, -6.4, 107.4, -6.1],
    rainfall_total_mm: null,
    rainfall_max_daily_mm: null,
    rainfall_days: 0,
  },
  {
    month: "2023-02",
    event_count: 81,
    verified_count: 81,
    precise_count: 0,
    affected_villages_count: 77,
    top_areas: ["Karangligar", "Tanjungmekar"],
    max_depth_cm: null,
    avg_depth_cm: null,
    bbox: [107.15, -6.5, 107.55, -6.05],
    rainfall_total_mm: null,
    rainfall_max_daily_mm: null,
    rainfall_days: 0,
  },
  {
    month: "2026-07",
    event_count: 33,
    verified_count: 33,
    precise_count: 33,
    affected_villages_count: 28,
    top_areas: ["Kiara", "Telukjambe"],
    max_depth_cm: 200,
    avg_depth_cm: 91.9,
    bbox: [107.2, -6.4, 107.5, -6.0],
    rainfall_total_mm: 2.5,
    rainfall_max_daily_mm: 1.3,
    rainfall_days: 31,
  },
];

describe("replay-filters", () => {
  it("formats Indonesian month labels cleanly", () => {
    expect(formatReplayMonthLong("2023-02")).toBe("Februari 2023");
    expect(formatReplayMonthLong("2025-12")).toBe("Desember 2025");
    expect(formatReplayMonthLong(null)).toBe("Semua periode");
    expect(formatReplayMonthShort("2024-01")).toBe("Jan 24");
    expect(formatReplayMonthShort("2025-08")).toBe("Agu 25");
  });

  it("builds MapLibre filters for inactive, single-month, and cumulative modes", () => {
    expect(buildFloodEventReplayFilter(false, "2023-02", "single")).toBeNull();
    expect(buildFloodEventReplayFilter(true, null, "single")).toBeNull();
    expect(buildFloodEventReplayFilter(true, "2023-02", "single")).toEqual([
      "==",
      ["coalesce", ["get", "event_month"], ""],
      "2023-02",
    ]);
    expect(buildFloodEventReplayFilter(true, "2023-02", "cumulative")).toEqual([
      "<=",
      ["coalesce", ["get", "event_month"], ""],
      "2023-02",
    ]);
  });

  it("computes cumulative summary up to target month", () => {
    expect(computeCumulativeReplaySummary(SAMPLE_FRAMES, "2023-02")).toEqual({
      eventCount: 91,
      verifiedCount: 91,
      preciseCount: 0,
      monthCount: 2,
    });
    expect(computeCumulativeReplaySummary(SAMPLE_FRAMES, "2026-07")).toEqual({
      eventCount: 124,
      verifiedCount: 124,
      preciseCount: 33,
      monthCount: 3,
    });
  });
});
