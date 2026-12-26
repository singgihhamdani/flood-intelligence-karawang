import { describe, expect, it } from "vitest";

import {
  formatEventDateByPrecision,
  formatNumberId,
  formatValueWithUnit,
  formatWibDate,
  formatWibDateTime,
} from "./index";

describe("WIB and number formatters (ADR-013)", () => {
  it("formats UTC ISO timestamps in Asia/Jakarta (WIB, UTC+7)", () => {
    expect(formatWibDateTime("2026-12-16T00:30:00Z")).toBe("16 Des 2026, 07:30 WIB");
    // 18:00 UTC crosses midnight into next calendar day in WIB (+07:00)
    expect(formatWibDateTime("2026-12-16T18:00:00Z")).toBe("17 Des 2026, 01:00 WIB");
    expect(formatWibDate("2026-12-16T18:00:00Z")).toBe("17 Des 2026");
  });

  it("handles null and invalid timestamps honestly", () => {
    expect(formatWibDateTime(null)).toBe("Belum tersedia");
    expect(formatWibDateTime("not-a-date")).toBe("Waktu tidak valid");
  });

  it("formats numbers in Indonesian locale and handles missing values", () => {
    expect(formatNumberId(1915.88)).toBe("1.915,88");
    expect(formatValueWithUnit(null, "mm/hari")).toBe("Data belum tersedia");
    expect(formatValueWithUnit(42.5, "mm/hari")).toBe("42,5 mm/hari");
  });

  it("formats event dates honestly according to time_precision", () => {
    expect(formatEventDateByPrecision("2026-07-02T07:06:31+07:00", "unknown")).toBe(
      "Tanggal kejadian tidak tercatat (survei lapangan)",
    );
    expect(formatEventDateByPrecision("2024-01-01T00:00:00+07:00", "year")).toBe("Tahun 2024");
    expect(formatEventDateByPrecision("2023-02-01T00:00:00+07:00", "month")).toBe("Feb 2023");
    expect(formatEventDateByPrecision("2025-03-14T00:00:00+07:00", "date")).toBe("14 Mar 2025");
  });
});
