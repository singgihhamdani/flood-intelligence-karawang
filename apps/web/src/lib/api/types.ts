import type {
  DataOrigin,
  DatasetLayerStatus,
  HotspotEvidenceClass,
  QualityStatus,
  ReviewStatus,
} from "@/lib/status/registry";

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

export type VillageEvidenceProfile = "e1_and_e2" | "e1_only" | "e2_reported_only";

export interface OverviewVillageRankItem {
  area_id: string;
  village_name: string;
  district_name: string;
  hotspot_count: number;
  hotspot_area_ha?: number | null;
  verified_event_count?: number;
  evidence_profile?: VillageEvidenceProfile;
  exposed_buildings: number | null;
  exposed_population?: number | null;
  exposed_facilities?: number | null;
  bbox?: [number, number, number, number] | null;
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
    items: OverviewVillageRankItem[];
    unavailable_reason: string | null;
  };
  pending_reviews: {
    status: "available" | "stale" | "unavailable";
    count: number | null;
    total_including_cropland?: number | null;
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

// ---------------------------------------------------------------------------
// P4: Hotspots, Village Ranking, Flood Events, Rainfall, Exposure
// ---------------------------------------------------------------------------

export type HotspotLandContext = "settlement" | "cropland" | "aquaculture" | "mixed" | "other";

export interface HotspotExposureSummary {
  buildings_count: number | null;
  building_area_m2: number | null;
  population_estimated: number | null;
  facilities_count: number | null;
  facility_breakdown: Record<string, number>;
  is_estimate: boolean;
  source_note: string;
}

export interface HotspotListItem {
  id: string;
  hotspot_code: string;
  evidence_class: HotspotEvidenceClass;
  review_status: ReviewStatus;
  land_context: HotspotLandContext;
  within_region: boolean;
  area_m2: number;
  area_ha: number;
  observation_count: number | null;
  detection_count: number | null;
  frequency_ratio: number | null;
  frequency_label: string | null;
  first_detected_at: string | null;
  last_detected_at: string | null;
  reported_event_count: number;
  primary_village: string | null;
  primary_district: string | null;
  centroid: [number, number];
  bbox: [number, number, number, number];
  land_fractions: Record<string, number>;
  physical_indicators: Record<string, unknown>;
  exposure_summary: HotspotExposureSummary;
  flags: string[];
  explanation: string;
}

export interface HotspotAreaOverlap {
  admin_area_id: string;
  code: string;
  name: string;
  level: string;
  overlap_ha: number;
}

export interface HotspotExposedFacility {
  id: string;
  name: string | null;
  facility_type: string;
  village_name: string | null;
}

export interface HotspotEvidenceItem {
  id: string;
  evidence_type: string;
  flood_event_id: string | null;
  event_title: string | null;
  event_start: string | null;
  time_precision?: string | null;
  location_precision: string | null;
  verification_status: string | null;
  source_reference: string | null;
  note: string | null;
  linked_at: string;
}

export interface HotspotReviewItem {
  id: string;
  reviewer_id: string;
  reviewer_name: string;
  from_status: ReviewStatus;
  to_status: ReviewStatus;
  reason: string;
  reviewed_at: string;
}

export interface HotspotDetail extends HotspotListItem {
  analysis_run_id: string;
  methodology_code: string;
  methodology_version: string;
  validation_status: string;
  areas: HotspotAreaOverlap[];
  exposed_facilities: HotspotExposedFacility[];
  evidence: HotspotEvidenceItem[];
  reviews: HotspotReviewItem[];
}

export interface HotspotSummary {
  within_region_total: number;
  active_total: number;
  settlement_and_mixed_active: number;
  cropland_active: number;
  by_evidence_class: Record<string, number>;
  by_land_context: Record<string, number>;
  by_review_status: Record<string, number>;
  note: string;
}

export interface VillageRankingItem {
  rank: number;
  admin_area_id: string;
  village_code: string;
  village_name: string;
  district_id: string | null;
  district_name: string;
  village_area_km2: number | null;
  bbox: [number, number, number, number] | null;
  hotspot_count: number;
  confirmed_count: number;
  hotspot_area_ha: number;
  verified_event_count: number;
  precise_event_count: number;
  latest_event_at: string | null;
  evidence_profile: VillageEvidenceProfile;
  exposed_buildings: number | null;
  total_buildings_in_village: number | null;
  exposed_building_area_m2: number | null;
  exposed_population: number | null;
  total_population_in_village: number | null;
  exposed_facilities: number | null;
  total_facilities_in_village: number | null;
  is_estimate: boolean;
  prototype_source: boolean;
}

export interface FloodEventItem {
  id: string;
  title: string;
  event_start: string;
  event_end: string | null;
  time_precision: string;
  location_precision: string;
  location_description: string | null;
  description: string | null;
  source_type: string;
  source_reference: string;
  source_url: string | null;
  reported_depth_cm: number | null;
  reported_impacts: Record<string, unknown>;
  verification_status: string;
  verified_by_name: string | null;
  verified_at: string | null;
  verification_note: string | null;
  data_origin: string;
  centroid: [number, number] | null;
  area_names: string[];
  linked_hotspot_count: number;
  created_at: string;
}

export interface FloodEventCreatePayload {
  title: string;
  event_start: string;
  event_end?: string | null;
  time_precision?: "exact" | "date" | "month" | "year" | "unknown";
  location_precision: "exact" | "approximate" | "street" | "village" | "district" | "regency";
  lon?: number | null;
  lat?: number | null;
  admin_area_id?: string | null;
  location_description?: string | null;
  description?: string | null;
  source_type: "bpbd" | "bnpb" | "pemda" | "field_survey" | "news_media" | "community" | "other";
  source_reference: string;
  source_url?: string | null;
  reported_depth_cm?: number | null;
  verification_status?: "unverified" | "under_review" | "verified" | "rejected";
}

export interface FloodEventUpdatePayload {
  title?: string;
  event_start?: string;
  event_end?: string | null;
  time_precision?: "exact" | "date" | "month" | "year" | "unknown";
  location_precision?: "exact" | "approximate" | "street" | "village" | "district" | "regency";
  lon?: number | null;
  lat?: number | null;
  location_description?: string | null;
  description?: string | null;
  source_type?: "bpbd" | "bnpb" | "pemda" | "field_survey" | "news_media" | "community" | "other";
  source_reference?: string;
  source_url?: string | null;
  reported_depth_cm?: number | null;
  verification_status?: "unverified" | "under_review" | "verified" | "rejected";
  verification_note?: string | null;
}

export interface FloodEventVerifyPayload {
  verification_status: "unverified" | "under_review" | "verified" | "rejected";
  verification_note?: string | null;
}

export interface FloodEventCreateResult {
  event: FloodEventItem;
  linked_area_count: number;
  linked_hotspot_ids: string[];
  promoted_hotspot_ids: string[];
  link_policy_note: string;
}

export interface FloodReplayMonth {
  month: string;
  event_count: number;
  verified_count: number;
  precise_count: number;
  affected_villages_count: number;
  top_areas: string[];
  max_depth_cm: number | null;
  avg_depth_cm: number | null;
  bbox: [number, number, number, number] | null;
  rainfall_total_mm: number | null;
  rainfall_max_daily_mm: number | null;
  rainfall_days: number;
}

export interface FloodReplayTimeline {
  region_code: string;
  total_events: number;
  verified_events: number;
  rainfall_min_date: string | null;
  rainfall_max_date: string | null;
  rainfall_source_note: string;
  frames: FloodReplayMonth[];
}

export interface FloodEventDeleteResult {
  id: string;
  deleted: boolean;
  recomputed_hotspot_count: number;
}

export interface RainfallZoneSummary {
  zone_id: string;
  zone_code: string;
  zone_name: string;
  zone_kind: "hydrological_unit" | "administrative_area";
  role: string | null;
  role_label: string | null;
  latest_date: string | null;
  latest_day_mm: number | null;
  rolling_3d_mm: number | null;
  rolling_7d_mm: number | null;
  rolling_30d_mm: number | null;
  intensity_class: string;
  bbox: [number, number, number, number] | null;
}

export interface RainfallZonesData {
  data_origin: "satellite_estimate";
  source_name: string;
  aggregation_tz: string;
  archive_start: string | null;
  archive_end: string | null;
  reservoir_notice: string;
  subbasins: RainfallZoneSummary[];
  districts: RainfallZoneSummary[];
}

export interface RainfallPoint {
  date: string;
  mean_mm: number;
  max_mm: number | null;
  min_mm: number | null;
  rolling_3d_mm: number;
  rolling_7d_mm: number;
  rolling_30d_mm: number;
}

export interface RainfallTimeseriesData {
  zone_id: string;
  zone_code: string;
  zone_name: string;
  zone_kind: "hydrological_unit" | "administrative_area";
  role: string | null;
  role_label: string | null;
  data_origin: "satellite_estimate";
  source_name: string;
  aggregation_tz: string;
  start_date: string | null;
  end_date: string | null;
  reservoir_notice: string;
  stats: {
    days_count: number;
    total_mm: number;
    mean_daily_mm: number;
    max_daily_mm: number;
    max_daily_date: string | null;
    rainy_days_ge_1mm: number;
    heavy_rain_days_ge_50mm: number;
  };
  series: RainfallPoint[];
}

export interface RainfallCompareGroup {
  role: string;
  role_label: string;
  zone_count: number;
  total_mm: number;
  max_daily_mm: number;
  daily: Array<{ date: string; mean_mm: number }>;
}

export interface RainfallCompareData {
  data_origin: "satellite_estimate";
  aggregation_tz: string;
  start_date: string | null;
  end_date: string | null;
  reservoir_notice: string;
  groups: RainfallCompareGroup[];
}

export type FacilityTypeCode =
  | "school"
  | "hospital"
  | "puskesmas"
  | "clinic"
  | "fire_station"
  | "police"
  | "government_office"
  | "evacuation_site"
  | "other";

export type FacilityVerificationStatus = "unverified" | "verified";

export interface FacilityItem {
  id: string;
  name: string | null;
  facility_type: FacilityTypeCode | string;
  verification_status: FacilityVerificationStatus | string;
  admin_area_id: string | null;
  admin_area_name: string | null;
  in_admin_region: boolean;
  source_feature_id: string | null;
  lon: number | null;
  lat: number | null;
  verification_note: string | null;
  verified_by: string | null;
  verified_at: string | null;
  manual_override: boolean;
  updated_at: string | null;
}

export interface FacilityCreatePayload {
  name: string;
  facility_type: FacilityTypeCode;
  lon: number;
  lat: number;
  verification_status?: FacilityVerificationStatus;
  verification_note?: string | null;
}

export interface FacilityUpdatePayload {
  name?: string;
  facility_type?: FacilityTypeCode;
  lon?: number;
  lat?: number;
  verification_status?: FacilityVerificationStatus;
  verification_note?: string | null;
}

export interface FacilityVerifyPayload {
  verification_status: FacilityVerificationStatus;
  verification_note?: string | null;
}

export interface FacilityDeleteResult {
  id: string;
  is_current: boolean;
  deactivated_at: string;
}

export interface FacilityBulkVerifyPayload {
  facility_ids: string[];
  verification_status: FacilityVerificationStatus;
  verification_note?: string | null;
}

export interface FacilityBulkVerifyResult {
  updated_count: number;
  verification_status: FacilityVerificationStatus;
  updated_ids: string[];
}

export interface AuditLogItem {
  id: number;
  occurred_at: string;
  actor_user_id: string | null;
  actor_name: string | null;
  actor_email: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  request_id: string | null;
  ip_address: string | null;
  details: Record<string, unknown>;
}

export interface UserSummaryItem {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  roles: string[];
  last_login_at: string | null;
  created_at: string;
}

export interface UserCreatePayload {
  email: string;
  full_name: string;
  password: string;
  roles: string[];
}

export interface UserUpdatePayload {
  full_name?: string;
  is_active?: boolean;
  roles?: string[];
  password?: string;
}

// ---------------------------------------------------------------------------
// FR-17 Tier C: Engine-Agnostic 2D Hydrodynamic Scenarios (SFINCS / HEC-RAS 2D)
// ---------------------------------------------------------------------------

export type ScenarioEngineType = "sfincs" | "hec_ras_2d" | "anuga" | "other";

export type ScenarioCategory =
  | "historical_event"
  | "design_return_period"
  | "compound_flooding"
  | "intervention_test"
  | "exploratory_prototype";

export type ScenarioCalibrationStatus =
  | "uncalibrated"
  | "partially_calibrated"
  | "calibrated_validated";

export type ScenarioHazardClass = "dry" | "low" | "moderate" | "high" | "extreme";

export interface ScenarioFrameItem {
  frame_index: number;
  step_time: string;
  offset_hours: number;
  depth_asset_id: string;
  depth_tile_url: string;
  velocity_asset_id: string | null;
  velocity_tile_url: string | null;
  inundated_area_ha: number | null;
  max_depth_m: number | null;
}

export interface ScenarioVillageImpact {
  area_id: string;
  village_code: string;
  village_name: string;
  district_name: string | null;
  inundated_area_ha_gt_005m: number;
  inundated_area_ha_gt_010m: number;
  inundated_area_ha_gt_050m: number;
  inundated_area_ha_gt_100m: number;
  max_depth_m: number;
  mean_wet_depth_m: number;
  peak_velocity_ms: number | null;
  peak_lon?: number | null;
  peak_lat?: number | null;
}

export interface ScenarioSummaryStats {
  wet_cell_count?: number;
  max_depth_m?: number;
  p95_depth_m?: number;
  mean_wet_depth_m?: number;
  inundated_area_ha_gt_005m?: number;
  inundated_area_ha_gt_010m?: number;
  inundated_area_ha_gt_050m?: number;
  inundated_area_ha_gt_100m?: number;
  peak_velocity_ms?: number | null;
  [key: string]: unknown;
}

export interface ScenarioSummaryItem {
  id: string;
  slug: string;
  title: string;
  description: string | null;
  engine_type: ScenarioEngineType;
  engine_version: string;
  scenario_category: ScenarioCategory;
  calibration_status: ScenarioCalibrationStatus;
  is_operational: boolean;
  grid_resolution_m: number;
  crs_epsg: number;
  vertical_datum: string;
  simulation_start: string;
  simulation_end: string;
  timestep_seconds: number;
  frame_count: number;
  summary_stats: ScenarioSummaryStats;
  boundary_conditions: Record<string, unknown>;
  validation_metrics: Record<string, unknown>;
  assumptions: string;
  limitations: string;
  disclaimer: string;
  max_depth_asset_id: string;
  max_depth_tile_url: string;
  max_velocity_asset_id: string | null;
  max_velocity_tile_url: string | null;
  bbox_wgs84: [number, number, number, number] | null;
  prototype_source: boolean;
  is_current: boolean;
  created_at: string;
}

export interface ScenarioListData {
  items: ScenarioSummaryItem[];
  total: number;
  terrain_tile_url: string | null;
  terrain_source_note: string | null;
}

export interface ScenarioDetailData extends ScenarioSummaryItem {
  frames: ScenarioFrameItem[];
  village_impacts: ScenarioVillageImpact[];
  terrain_tile_url: string | null;
  terrain_source_note: string | null;
}

export interface ScenarioPointQueryData {
  scenario_slug: string;
  lon: number;
  lat: number;
  frame_index: number | null;
  step_time: string | null;
  is_wet: boolean;
  depth_m: number | null;
  velocity_ms: number | null;
  depth_velocity_product: number | null;
  hazard_class: ScenarioHazardClass;
  hazard_label: string;
  vertical_datum: string;
  calibration_status: ScenarioCalibrationStatus;
  is_operational: boolean;
  disclaimer: string;
}

export interface ScenarioVillageDelta {
  area_id: string;
  village_code: string;
  village_name: string;
  district_name: string | null;
  baseline_area_ha_gt_010m: number;
  target_area_ha_gt_010m: number;
  delta_area_ha_gt_010m: number;
  baseline_area_ha_gt_050m: number;
  target_area_ha_gt_050m: number;
  delta_area_ha_gt_050m: number;
  baseline_max_depth_m: number;
  target_max_depth_m: number;
  delta_max_depth_m: number;
  peak_lon: number | null;
  peak_lat: number | null;
}

export interface ScenarioComparisonData {
  baseline_slug: string;
  baseline_title: string;
  target_slug: string;
  target_title: string;
  baseline_area_ha_gt_010m: number;
  target_area_ha_gt_010m: number;
  delta_area_ha_gt_010m: number;
  delta_area_pct_gt_010m: number | null;
  baseline_area_ha_gt_050m: number;
  target_area_ha_gt_050m: number;
  delta_area_ha_gt_050m: number;
  delta_area_pct_gt_050m: number | null;
  baseline_area_ha_gt_100m: number;
  target_area_ha_gt_100m: number;
  delta_area_ha_gt_100m: number;
  delta_area_pct_gt_100m: number | null;
  baseline_max_depth_m: number;
  target_max_depth_m: number;
  delta_max_depth_m: number;
  baseline_mean_cn: number | null;
  target_mean_cn: number | null;
  delta_mean_cn: number | null;
  baseline_mean_smax_mm: number | null;
  target_mean_smax_mm: number | null;
  landuse_change_summary: Record<string, unknown>;
  villages_increased_count: number;
  villages: ScenarioVillageDelta[];
}

// ---------------------------------------------------------------------------
// Real-time 7-day Weather & Rainfall Forecast (Official BMKG + Open-Meteo)
// ---------------------------------------------------------------------------

export type WeatherCategory =
  | "clear"
  | "partly_cloudy"
  | "cloudy"
  | "fog"
  | "drizzle"
  | "rain"
  | "heavy_rain"
  | "thunderstorm";

export type WeatherUpstreamStatus = "ok" | "unavailable";

export interface WeatherStationItem {
  id: string;
  name: string;
  short_name: string;
  role: string;
  role_label: string;
  lat: number;
  lon: number;
  bmkg_adm4: string;
}

export interface WeatherCurrentData {
  observed_at: string;
  temp_c: number | null;
  humidity_pct: number | null;
  precipitation_mm: number | null;
  precipitation_prob_pct: number | null;
  wind_speed_kmh: number | null;
  weather_label: string;
  weather_category: WeatherCategory;
  bmkg_weather_desc: string | null;
  rain_next_24h_mm: number | null;
  max_prob_next_24h_pct: number | null;
}

export interface WeatherHourlyPoint {
  time: string;
  temp_c: number | null;
  humidity_pct: number | null;
  precipitation_mm: number | null;
  precipitation_prob_pct: number | null;
  wind_speed_kmh: number | null;
  weather_code: number | null;
  weather_label: string;
  weather_category: WeatherCategory;
}

export interface WeatherDailyPoint {
  date: string;
  temp_max_c: number | null;
  temp_min_c: number | null;
  precipitation_sum_mm: number | null;
  precipitation_prob_max_pct: number | null;
  wind_speed_max_kmh: number | null;
  weather_code: number | null;
  weather_label: string;
  weather_category: WeatherCategory;
}

export interface BmkgSlotItem {
  local_datetime: string;
  weather_desc: string;
  weather_category: WeatherCategory;
  temp_c: number | null;
  humidity_pct: number | null;
  wind_speed_kmh: number | null;
  wind_dir: string | null;
  cloud_cover_pct: number | null;
}

export interface WeatherForecastData {
  station: WeatherStationItem;
  stations: WeatherStationItem[];
  fetched_at_wib: string;
  timezone: string;
  bmkg_status: WeatherUpstreamStatus;
  bmkg_location_label: string | null;
  open_meteo_status: WeatherUpstreamStatus;
  source_attribution: string;
  meteorological_notice: string;
  current: WeatherCurrentData | null;
  hourly: WeatherHourlyPoint[];
  daily: WeatherDailyPoint[];
  bmkg_slots: BmkgSlotItem[];
}

export interface WeatherOverviewStation {
  station_id: string;
  station_name: string;
  role_label: string;
  bmkg_location_label: string | null;
  temp_c: number | null;
  humidity_pct: number | null;
  wind_speed_kmh: number | null;
  weather_label: string;
  weather_category: WeatherCategory;
  rain_next_24h_mm: number | null;
  max_prob_next_24h_pct: number | null;
  rain_24h_class: string;
  rain_24h_label: string;
  bmkg_status: WeatherUpstreamStatus;
  open_meteo_status: WeatherUpstreamStatus;
}

export interface WeatherOverviewSummaryData {
  fetched_at_wib: string;
  source_attribution: string;
  meteorological_notice: string;
  stations: WeatherOverviewStation[];
}
