import { describe, expect, it } from "vitest";

import {
  classifyRain24hTone,
  extractHourLabel,
  filterHourlyByDate,
  formatFullDayDateId,
  formatShortDayId,
} from "@/features/rainfall/weather-helpers";
import type { WeatherHourlyPoint } from "@/lib/api/types";

const SAMPLE_HOURLY: WeatherHourlyPoint[] = [
  {
    time: "2026-12-27T00:00",
    temp_c: 25,
    humidity_pct: 90,
    precipitation_mm: 0.4,
    precipitation_prob_pct: 40,
    wind_speed_kmh: 6,
    weather_code: 3,
    weather_label: "Berawan",
    weather_category: "cloudy",
  },
  {
    time: "2026-12-27T06:00",
    temp_c: 26,
    humidity_pct: 85,
    precipitation_mm: 2.1,
    precipitation_prob_pct: 70,
    wind_speed_kmh: 8,
    weather_code: 61,
    weather_label: "Hujan Ringan",
    weather_category: "rain",
  },
  {
    time: "2026-12-28T00:00",
    temp_c: 24,
    humidity_pct: 92,
    precipitation_mm: 0.0,
    precipitation_prob_pct: 15,
    wind_speed_kmh: 5,
    weather_code: 1,
    weather_label: "Cerah Berawan",
    weather_category: "partly_cloudy",
  },
];

describe("weather-helpers", () => {
  it("formats Indonesian short day and full date cleanly", () => {
    // 2026-12-27 is Sunday (Minggu)
    expect(formatShortDayId("2026-12-27")).toBe("Min");
    expect(formatFullDayDateId("2026-12-27")).toContain("Minggu");
  });

  it("extracts WIB HH.MM hour labels cleanly", () => {
    expect(extractHourLabel("2026-12-27T15:00")).toBe("15.00");
    expect(extractHourLabel("2026-12-27 09:00:00")).toBe("09.00");
  });

  it("filters hourly points by selected date", () => {
    const day1 = filterHourlyByDate(SAMPLE_HOURLY, "2026-12-27");
    expect(day1).toHaveLength(2);
    const day2 = filterHourlyByDate(SAMPLE_HOURLY, "2026-12-28");
    expect(day2).toHaveLength(1);
    expect(day2[0]?.time).toBe("2026-12-28T00:00");
  });

  it("maps rainfall intensity tone classes", () => {
    expect(classifyRain24hTone("very_heavy")).toContain("rose");
    expect(classifyRain24hTone("heavy")).toContain("orange");
    expect(classifyRain24hTone("dry")).toContain("slate");
  });
});
