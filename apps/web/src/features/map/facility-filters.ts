import type { ExpressionSpecification, FilterSpecification } from "maplibre-gl";

export const CRITICAL_FACILITIES_LAYER_SLUG = "karawang-critical-facilities-osm";

export type FacilityCategoryId = "health" | "emergency_gov" | "evacuation" | "school";

export interface FacilityCategoryDefinition {
  id: FacilityCategoryId;
  label: string;
  legendLabel: string;
  color: string;
  facilityTypes: readonly string[];
}

export const FACILITY_CATEGORIES: readonly FacilityCategoryDefinition[] = [
  {
    id: "health",
    label: "Kesehatan",
    legendLabel: "RS / Puskesmas / Klinik",
    color: "#DC2626",
    facilityTypes: ["hospital", "puskesmas", "clinic"],
  },
  {
    id: "emergency_gov",
    label: "Darurat",
    legendLabel: "Pemerintahan / Polisi / Damkar",
    color: "#334155",
    facilityTypes: ["government_office", "police", "fire_station", "other"],
  },
  {
    id: "evacuation",
    label: "Evakuasi",
    legendLabel: "Titik evakuasi",
    color: "#16A34A",
    facilityTypes: ["evacuation_site"],
  },
  {
    id: "school",
    label: "Sekolah",
    legendLabel: "Sekolah",
    color: "#2563EB",
    facilityTypes: ["school"],
  },
];

/**
 * Smart default: highlight health, emergency/government, and evacuation facilities first
 * while keeping the 1,500+ school points one click away to avoid county-zoom overplotting.
 */
export const DEFAULT_FACILITY_CATEGORIES: Record<FacilityCategoryId, boolean> = {
  health: true,
  emergency_gov: true,
  evacuation: true,
  school: false,
};

export const ALL_FACILITY_CATEGORIES_ENABLED: Record<FacilityCategoryId, boolean> = {
  health: true,
  emergency_gov: true,
  evacuation: true,
  school: true,
};

export const FACILITY_TYPE_DISPLAY: Record<
  string,
  { label: string; color: string; categoryId: FacilityCategoryId }
> = {
  hospital: { label: "Rumah Sakit", color: "#DC2626", categoryId: "health" },
  puskesmas: { label: "Puskesmas", color: "#EF4444", categoryId: "health" },
  clinic: { label: "Klinik", color: "#F87171", categoryId: "health" },
  fire_station: { label: "Pemadam Kebakaran", color: "#EA580C", categoryId: "emergency_gov" },
  police: { label: "Kantor Polisi", color: "#1E293B", categoryId: "emergency_gov" },
  government_office: {
    label: "Kantor Pemerintahan",
    color: "#334155",
    categoryId: "emergency_gov",
  },
  evacuation_site: { label: "Titik Evakuasi", color: "#16A34A", categoryId: "evacuation" },
  school: { label: "Sekolah", color: "#2563EB", categoryId: "school" },
  other: { label: "Fasilitas Lainnya", color: "#64748B", categoryId: "emergency_gov" },
};

export function getAllowedFacilityTypes(categories: Record<FacilityCategoryId, boolean>): string[] {
  const types: string[] = [];
  for (const cat of FACILITY_CATEGORIES) {
    if (categories[cat.id]) {
      types.push(...cat.facilityTypes);
    }
  }
  return types;
}

/**
 * Build a client-side MapLibre filter expression so toggling facility chips or Karawang boundary
 * clipping updates in <1ms without re-fetching GeoJSON.
 */
export function buildFacilityMapLibreFilter(
  categories: Record<FacilityCategoryId, boolean>,
  withinRegionOnly: boolean,
): FilterSpecification {
  const allowed = getAllowedFacilityTypes(categories);
  if (allowed.length === 0) {
    return ["==", ["get", "facility_type"], "__none__"] as FilterSpecification;
  }

  const typeFilter: ExpressionSpecification = [
    "in",
    ["get", "facility_type"],
    ["literal", allowed],
  ];

  if (!withinRegionOnly) {
    return typeFilter;
  }

  return ["all", ["==", ["get", "in_admin_region"], true], typeFilter] as FilterSpecification;
}

/**
 * Zoom-adaptive circle radius with priority hierarchy so hospitals, puskesmas, fire stations,
 * and evacuation sites stay prominent while dense schools remain compact at county zoom.
 */
export function buildFacilityCircleRadiusExpression(): ExpressionSpecification {
  const tierRadius = (
    priority: number,
    secondary: number,
    school: number,
  ): ExpressionSpecification => [
    "match",
    ["get", "facility_type"],
    ["hospital", "puskesmas", "fire_station", "evacuation_site"],
    priority,
    ["clinic", "police", "government_office"],
    secondary,
    school,
  ];

  return [
    "interpolate",
    ["linear"],
    ["zoom"],
    9,
    tierRadius(3.8, 3.1, 2.2),
    11.5,
    tierRadius(4.8, 4.0, 3.2),
    14,
    tierRadius(6.2, 5.4, 4.6),
  ];
}

/**
 * Higher sort key draws on top: critical response & health points always render above schools.
 */
export function buildFacilitySortKeyExpression(): ExpressionSpecification {
  return [
    "match",
    ["get", "facility_type"],
    ["evacuation_site", "hospital", "fire_station", "puskesmas"],
    3,
    ["clinic", "police", "government_office"],
    2,
    1,
  ];
}
