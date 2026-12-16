import { describe, expect, it } from "vitest";

import { formatNumberId, formatValueWithUnit, formatWibDate, formatWibDateTime } from "./index";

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
});
