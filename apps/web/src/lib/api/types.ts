import type { DataOrigin, DatasetLayerStatus, QualityStatus } from "@/lib/status/registry";

export interface ApiEnvelope<T> {
  data: T;
}

export interface PaginationMeta {
  total: number;
  limit: number;
  offset: number;
}

export interface PaginatedEnvelope<T> {
  data: T[];
  meta: PaginationMeta;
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

export interface AuthUser {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  roles: string[];
  permissions: string[];
  last_login_at: string | null;
}

export interface AreaSummary {
  id: string;
  code: string;
  name: string;
  level: "regency" | "district" | "village" | string;
  village_type: string | null;
  parent_id: string | null;
  parent_name: string | null;
  area_km2: number | null;
  bbox: [number, number, number, number] | null;
}

export interface DataAsset {
  id: string;
  dataset_id: string;
  version: number;
  asset_key: string;
  asset_type: string;
  storage_uri: string | null;
  checksum_sha256: string | null;
  size_bytes: number | null;
  crs_epsg: number | null;
  source_crs: string | null;
  resolution_m: number | null;
  acquisition_start: string | null;
  acquisition_end: string | null;
  acquired_at: string | null;
  processed_at: string | null;
  produced_by_job_id: string | null;
  parameters: Record<string, unknown> | null;
  raster_metadata: Record<string, unknown> | null;
  status: string;
  is_current: boolean;
  superseded_by_id: string | null;
}

export interface DataQualityCheck {
  id: string;
  dataset_id: string;
  asset_id: string | null;
  job_id: string | null;
  check_type: string;
  result: "passed" | "warning" | "failed";
  metric_value: number | null;
  threshold: string | null;
  details: Record<string, unknown> | null;
  checked_at: string;
}

export interface DatasetSummary {
  id: string;
  slug: string;
  name: string;
  description: string | null;
  provider: string;
  source_type: string;
  source_reference: string | null;
  source_url: string | null;
  data_type: "raster" | "vector" | "tabular" | "timeseries";
  data_origin: DataOrigin;
  layer_group: LayerGroupCode | null;
  spatial_resolution_m: number | null;
  resolution_note: string | null;
  temporal_resolution: string | null;
  temporal_coverage_start: string | null;
  temporal_coverage_end: string | null;
  native_crs: string | null;
  units: string | null;
  license: string;
  license_url: string | null;
  citation: string | null;
  limitations: string | null;
  status: DatasetLayerStatus;
  quality_status: QualityStatus;
  visibility: "internal" | "public";
  prototype_source: boolean;
  is_demo: boolean;
  last_acquired_at: string | null;
  last_processed_at: string | null;
  asset_count: number;
  latest_version: number;
  layer_slugs: string[];
  qa_counts: Record<string, number>;
}

export interface DatasetDetail extends DatasetSummary {
  assets: DataAsset[];
  quality_checks: DataQualityCheck[];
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
  terrain_tile_url?: string | null;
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
