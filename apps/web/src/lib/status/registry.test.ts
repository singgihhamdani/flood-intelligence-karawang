import { describe, expect, it } from "vitest";

import {
  DATA_ORIGIN_REGISTRY,
  DATASET_LAYER_STATUS_REGISTRY,
  HOTSPOT_EVIDENCE_REGISTRY,
  PROTOTYPE_SOURCE_DESCRIPTOR,
  getDataOriginDescriptor,
  getStatusDescriptor,
} from "./registry";

describe("status registry", () => {
  it("defines non-empty Indonesian labels and icons for all dataset/layer statuses", () => {
    for (const [key, entry] of Object.entries(DATASET_LAYER_STATUS_REGISTRY)) {
      expect(entry.label.length).toBeGreaterThan(0);
      expect(entry.icon).toBeDefined();
      expect(getStatusDescriptor(key).label).toBe(entry.label);
    }
  });

  it("defines all 6 ADR-010 data origins including explicit DEMO DATA", () => {
    expect(Object.keys(DATA_ORIGIN_REGISTRY)).toHaveLength(6);
    expect(getDataOriginDescriptor("demo").label).toBe("DEMO DATA");
    expect(getDataOriginDescriptor("satellite_estimate").label).toBe("Estimasi satelit");
  });

  it("exposes prototype non-official label and 4 hotspot evidence classes", () => {
    expect(PROTOTYPE_SOURCE_DESCRIPTOR.label).toBe("Non-resmi (prototype)");
    expect(Object.keys(HOTSPOT_EVIDENCE_REGISTRY)).toEqual([
      "confirmed",
      "satellite_indicated",
      "reported",
      "topographic_potential",
    ]);
  });

  it("disambiguates overlapping keys cleanly via explicit domain", () => {
    expect(getStatusDescriptor("failed", "dataset").label).toBe("Gagal");
    expect(getStatusDescriptor("failed", "quality").label).toBe("Gagal QA");
    expect(getStatusDescriptor("confirmed", "evidence").tone).toBe("danger");
    expect(getStatusDescriptor("confirmed", "review").tone).toBe("success");
  });

  it("falls back safely on unknown status values", () => {
    const unknown = getStatusDescriptor("custom_unknown");
    expect(unknown.label).toBe("custom_unknown");
    expect(unknown.icon).toBeDefined();
  });
});
