import type { DataOrigin, DatasetLayerStatus } from "@/lib/status/registry";

export interface ApiEnvelope<T> {
  data: T;
}

export interface ProblemDetail {
  type: string;
  title: string;
  status: number;
  detail: string;
  instance?: string;
  request_id?: string | null;
  errors?: Array<{ loc: string[]; message: string; type: string }>;
}

export interface RegionViewConfig {
  bbox: [number, number, number, number];
  center: [number, number];
  zoom: number;
  is_approximate: boolean;
  note: string;
}

export interface RegionCurrent {
  code: string;
  name: string;
  province: string;
  metric_epsg: number;
  metric_crs_name: string;
  timezone: string;
  admin_hierarchy: string[];
  default_view: RegionViewConfig;
  hydro_view: RegionViewConfig;
  prototype_mode: boolean;
  prototype_disclaimer: string;
  settings: Record<string, unknown>;
}

export interface OverviewIndicator {
  key: string;
  label: string;
  status: "available" | "stale" | "unavailable";
  value: number | null;
  unit: string | null;
  period: string | null;
  source: string | null;
  data_origin: DataOrigin | null;
  prototype_source: boolean;
  updated_at: string | null;
  unavailable_reason: string | null;
}

export interface OverviewData {
  region: {
    code: string;
    name: string;
    metric_epsg: number;
    timezone: string;
  };
  prototype_mode: boolean;
  prototype_notice: string;
  freshness: {
    status: "available" | "stale" | "unavailable";
    last_updated_at: string | null;
    available_datasets: number;
    total_planned_datasets: number;
    note: string;
  };
  indicators: OverviewIndicator[];
  top_villages: {
    status: "available" | "stale" | "unavailable";
    items: Array<{
      area_id: string;
      village_name: string;
      district_name: string;
      hotspot_count: number;
      exposed_buildings: number | null;
    }>;
    unavailable_reason: string | null;
  };
  pending_reviews: {
    status: "available" | "stale" | "unavailable";
    count: number | null;
    unavailable_reason: string | null;
  };
}

export type LayerGroupCode =
  | "administrative"
  | "rivers_hydrology"
  | "elevation_terrain"
  | "rainfall"
  | "satellite_imagery"
  | "flood_events_detection"
  | "inundation_hotspots"
  | "buildings_population"
  | "risk_exposure";

export interface LegendItem {
  label: string;
  color: string;
  swatch: "fill" | "line" | "point" | "gradient";
  description?: string | null;
}

export interface LayerLegend {
  title: string;
  unit?: string | null;
  items: LegendItem[];
}

export interface LayerGroup {
  code: LayerGroupCode;
  label: string;
  description: string;
  sort_order: number;
}

export interface MapLayer {
  id: string;
  slug: string;
  name: string;
  group_code: LayerGroupCode;
  layer_type: "geojson" | "vector_tiles" | "raster_tiles" | "gee_tiles";
  status: DatasetLayerStatus;
  data_origin: DataOrigin;
  prototype_source: boolean;
  is_demo: boolean;
  visibility: "internal" | "public";
  source_provider: string;
  source_reference: string | null;
  resolution_note: string;
  period_note: string;
  updated_at: string | null;
  license: string;
  limitations: string;
  unavailable_reason: string | null;
  default_visible: boolean;
  default_opacity: number;
  is_temporal: boolean;
  min_zoom: number;
  max_zoom: number;
  sort_order: number;
  source_config: Record<string, unknown>;
  style: Record<string, unknown>;
  legend: LayerLegend;
}

export interface LayerRegistryData {
  groups: LayerGroup[];
  layers: MapLayer[];
}
