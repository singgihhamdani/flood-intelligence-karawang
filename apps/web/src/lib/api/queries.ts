import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiProblemError, apiFetch, apiFetchPaginated } from "@/lib/api/client";
import type {
  AreaSummary,
  AuditLogItem,
  AuthUser,
  DatasetDetail,
  DatasetSummary,
  FacilityBulkVerifyPayload,
  FacilityBulkVerifyResult,
  FacilityCreatePayload,
  FacilityDeleteResult,
  FacilityItem,
  FacilityUpdatePayload,
  FacilityVerifyPayload,
  FloodEventCreatePayload,
  FloodEventCreateResult,
  FloodEventDeleteResult,
  FloodEventItem,
  FloodEventUpdatePayload,
  FloodEventVerifyPayload,
  FloodReplayTimeline,
  HotspotDetail,
  HotspotListItem,
  HotspotReviewItem,
  HotspotSummary,
  LayerRegistryData,
  OverviewData,
  RainfallCompareData,
  RainfallTimeseriesData,
  RainfallZonesData,
  RegionCurrent,
  ScenarioComparisonData,
  ScenarioDetailData,
  ScenarioListData,
  ScenarioPointQueryData,
  UserCreatePayload,
  UserSummaryItem,
  UserUpdatePayload,
  VillageRankingItem,
  WeatherForecastData,
  WeatherOverviewSummaryData,
} from "@/lib/api/types";

export function useCurrentUser() {
  return useQuery<AuthUser | null>({
    queryKey: ["auth", "me"],
    queryFn: async () => {
      try {
        return await apiFetch<AuthUser>("/api/v1/auth/me");
      } catch (err) {
        if (err instanceof ApiProblemError && err.status === 401) {
          return null;
        }
        throw err;
      }
    },
    staleTime: 2 * 60 * 1000,
    retry: false,
  });
}

export function useLoginMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: { email: string; password: string }) =>
      apiFetch<AuthUser>("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: (user) => {
      qc.setQueryData(["auth", "me"], user);
      void qc.invalidateQueries({ queryKey: ["layers"] });
      void qc.invalidateQueries({ queryKey: ["datasets"] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });
}

export function useLogoutMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () =>
      apiFetch<{ status: string }>("/api/v1/auth/logout", {
        method: "POST",
      }),
    onSuccess: () => {
      qc.setQueryData(["auth", "me"], null);
    },
  });
}

export function useCurrentRegion() {
  return useQuery({
    queryKey: ["regions", "current"],
    queryFn: () => apiFetch<RegionCurrent>("/api/v1/regions/current"),
    staleTime: 5 * 60 * 1000,
  });
}

export function useOverview() {
  return useQuery({
    queryKey: ["overview"],
    queryFn: () => apiFetch<OverviewData>("/api/v1/overview"),
    staleTime: 60 * 1000,
  });
}

export function useLayerRegistry() {
  return useQuery({
    queryKey: ["layers"],
    queryFn: () => apiFetch<LayerRegistryData>("/api/v1/layers"),
    staleTime: 60 * 1000,
  });
}

export function useAreaSearch(query: string) {
  const trimmed = query.trim();
  return useQuery({
    queryKey: ["areas", "search", trimmed],
    queryFn: () =>
      apiFetch<AreaSummary[]>(`/api/v1/areas/search?q=${encodeURIComponent(trimmed)}&limit=12`),
    enabled: trimmed.length >= 2,
    staleTime: 60 * 1000,
  });
}

export function useAreasList(level: "district" | "village" = "district") {
  return useQuery({
    queryKey: ["areas", "list", level],
    queryFn: () => apiFetchPaginated<AreaSummary>(`/api/v1/areas?level=${level}&limit=400`),
    staleTime: 5 * 60 * 1000,
  });
}

export function useDatasets(filters?: { q?: string; layer_group?: string; data_origin?: string }) {
  const params = new URLSearchParams();
  params.set("limit", "100");
  if (filters?.q?.trim()) {
    params.set("q", filters.q.trim());
  }
  if (filters?.layer_group) {
    params.set("layer_group", filters.layer_group);
  }
  if (filters?.data_origin) {
    params.set("data_origin", filters.data_origin);
  }
  const qs = params.toString();
  return useQuery({
    queryKey: ["datasets", qs],
    queryFn: () => apiFetchPaginated<DatasetSummary>(`/api/v1/datasets?${qs}`),
    staleTime: 60 * 1000,
  });
}

export function useDatasetDetail(slugOrId: string | null) {
  return useQuery({
    queryKey: ["datasets", "detail", slugOrId],
    queryFn: () => apiFetch<DatasetDetail>(`/api/v1/datasets/${encodeURIComponent(slugOrId!)}`),
    enabled: Boolean(slugOrId),
    staleTime: 60 * 1000,
  });
}

// ---------------------------------------------------------------------------
// P4 Hooks: Hotspots, Village Ranking, Flood Events, Rainfall
// ---------------------------------------------------------------------------

export function useHotspotSummary(withinRegion = true) {
  return useQuery({
    queryKey: ["hotspots", "summary", withinRegion],
    queryFn: () =>
      apiFetch<HotspotSummary>(`/api/v1/hotspots/summary?within_region=${String(withinRegion)}`),
    staleTime: 30 * 1000,
  });
}

export interface HotspotListFilters {
  land_context?: string;
  evidence_class?: string;
  review_status?: string;
  admin_area_id?: string;
  q?: string;
  sort_by?: string;
  limit?: number;
  offset?: number;
}

export function useHotspots(filters: HotspotListFilters) {
  const params = new URLSearchParams();
  params.set("within_region", "true");
  params.set("land_context", filters.land_context || "settlement_and_mixed");
  params.set("review_status", filters.review_status || "active");
  params.set("sort_by", filters.sort_by || "priority");
  params.set("limit", String(filters.limit ?? 40));
  params.set("offset", String(filters.offset ?? 0));
  if (filters.evidence_class) {
    params.set("evidence_class", filters.evidence_class);
  }
  if (filters.admin_area_id) {
    params.set("admin_area_id", filters.admin_area_id);
  }
  if (filters.q?.trim()) {
    params.set("q", filters.q.trim());
  }
  const qs = params.toString();
  return useQuery({
    queryKey: ["hotspots", "list", qs],
    queryFn: () => apiFetchPaginated<HotspotListItem>(`/api/v1/hotspots?${qs}`),
    staleTime: 30 * 1000,
  });
}

export function useHotspotDetail(hotspotId: string | null) {
  return useQuery({
    queryKey: ["hotspots", "detail", hotspotId],
    queryFn: () => apiFetch<HotspotDetail>(`/api/v1/hotspots/${encodeURIComponent(hotspotId!)}`),
    enabled: Boolean(hotspotId),
    staleTime: 15 * 1000,
  });
}

export function useCreateHotspotReview() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: {
      hotspotId: string;
      to_status: "unreviewed" | "under_review" | "confirmed" | "rejected";
      reason: string;
    }) =>
      apiFetch<{ review: HotspotReviewItem; hotspot: HotspotDetail }>(
        `/api/v1/hotspots/${encodeURIComponent(payload.hotspotId)}/reviews`,
        {
          method: "POST",
          body: JSON.stringify({ to_status: payload.to_status, reason: payload.reason }),
        },
      ),
    onSuccess: (res) => {
      qc.setQueryData(["hotspots", "detail", res.hotspot.id], res.hotspot);
      void qc.invalidateQueries({ queryKey: ["hotspots", "list"] });
      void qc.invalidateQueries({ queryKey: ["hotspots", "summary"] });
      void qc.invalidateQueries({ queryKey: ["hotspots", "village-ranking"] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });
}

export function useVillageRanking(filters: {
  land_scope: "settlement_and_mixed" | "all_active";
  evidence_filter?: "all" | "e1_and_e2" | "e1_only" | "e2_reported_only";
  district_id?: string;
  sort_by: "buildings" | "population" | "facilities" | "hotspot_area" | "hotspot_count" | "events";
  limit?: number;
  offset?: number;
}) {
  const params = new URLSearchParams();
  params.set("land_scope", filters.land_scope);
  if (filters.evidence_filter && filters.evidence_filter !== "all") {
    params.set("evidence_filter", filters.evidence_filter);
  }
  params.set("sort_by", filters.sort_by);
  params.set("limit", String(filters.limit ?? 50));
  params.set("offset", String(filters.offset ?? 0));
  if (filters.district_id) {
    params.set("district_id", filters.district_id);
  }
  const qs = params.toString();
  return useQuery({
    queryKey: ["hotspots", "village-ranking", qs],
    queryFn: () => apiFetchPaginated<VillageRankingItem>(`/api/v1/hotspots/village-ranking?${qs}`),
    staleTime: 60 * 1000,
  });
}

export interface FloodEventListFilters {
  verification_status?: string;
  location_precision?: string;
  q?: string;
  limit?: number;
  offset?: number;
}

export function useFloodEvents(filters?: FloodEventListFilters) {
  const params = new URLSearchParams();
  params.set("limit", String(filters?.limit ?? 100));
  if (filters?.offset) {
    params.set("offset", String(filters.offset));
  }
  if (filters?.verification_status) {
    params.set("verification_status", filters.verification_status);
  }
  if (filters?.location_precision) {
    params.set("location_precision", filters.location_precision);
  }
  if (filters?.q?.trim()) {
    params.set("q", filters.q.trim());
  }
  const qs = params.toString();
  return useQuery({
    queryKey: ["flood-events", "list", qs],
    queryFn: () => apiFetchPaginated<FloodEventItem>(`/api/v1/flood-events?${qs}`),
    staleTime: 30 * 1000,
  });
}

export function useFloodReplayTimeline(enabled = true) {
  return useQuery({
    queryKey: ["flood-events", "replay-timeline"],
    queryFn: () => apiFetch<FloodReplayTimeline>("/api/v1/flood-events/replay-timeline"),
    enabled,
    staleTime: 60 * 1000,
  });
}

export function useCreateFloodEvent() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: FloodEventCreatePayload) =>
      apiFetch<FloodEventCreateResult>("/api/v1/flood-events", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["flood-events"] });
      void qc.invalidateQueries({ queryKey: ["hotspots"] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
      void qc.invalidateQueries({ queryKey: ["layers"] });
    },
  });
}

export function useUpdateFloodEvent() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: FloodEventUpdatePayload }) =>
      apiFetch<FloodEventItem>(`/api/v1/flood-events/${encodeURIComponent(id)}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["flood-events"] });
      void qc.invalidateQueries({ queryKey: ["hotspots"] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });
}

export function useVerifyFloodEvent() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: FloodEventVerifyPayload }) =>
      apiFetch<FloodEventItem>(`/api/v1/flood-events/${encodeURIComponent(id)}/verify`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["flood-events"] });
      void qc.invalidateQueries({ queryKey: ["hotspots"] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });
}

export function useDeleteFloodEvent() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, reason }: { id: string; reason?: string }) => {
      const qs = reason?.trim() ? `?reason=${encodeURIComponent(reason.trim())}` : "";
      return apiFetch<FloodEventDeleteResult>(
        `/api/v1/flood-events/${encodeURIComponent(id)}${qs}`,
        { method: "DELETE" },
      );
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["flood-events"] });
      void qc.invalidateQueries({ queryKey: ["hotspots"] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });
}

export function useRainfallZones() {
  return useQuery({
    queryKey: ["rainfall", "zones"],
    queryFn: () => apiFetch<RainfallZonesData>("/api/v1/rainfall/zones"),
    staleTime: 5 * 60 * 1000,
  });
}

export function useRainfallTimeseries(params: {
  zone_kind: "hydrological_unit" | "administrative_area";
  zone_id: string | null;
  start_date?: string;
  end_date?: string;
  days?: number;
}) {
  const qs = new URLSearchParams();
  qs.set("zone_kind", params.zone_kind);
  if (params.zone_id) {
    qs.set("zone_id", params.zone_id);
  }
  if (params.start_date) {
    qs.set("start_date", params.start_date);
  }
  if (params.end_date) {
    qs.set("end_date", params.end_date);
  }
  if (params.days && !params.start_date) {
    qs.set("days", String(params.days));
  }
  const queryStr = qs.toString();
  return useQuery({
    queryKey: ["rainfall", "timeseries", queryStr],
    queryFn: () => apiFetch<RainfallTimeseriesData>(`/api/v1/rainfall/timeseries?${queryStr}`),
    enabled: Boolean(params.zone_id),
    staleTime: 5 * 60 * 1000,
  });
}

export function useRainfallCompare(params: {
  start_date?: string;
  end_date?: string;
  days?: number;
}) {
  const qs = new URLSearchParams();
  if (params.start_date) {
    qs.set("start_date", params.start_date);
  }
  if (params.end_date) {
    qs.set("end_date", params.end_date);
  }
  if (params.days && !params.start_date) {
    qs.set("days", String(params.days));
  }
  const queryStr = qs.toString();
  return useQuery({
    queryKey: ["rainfall", "compare", queryStr],
    queryFn: () => apiFetch<RainfallCompareData>(`/api/v1/rainfall/compare?${queryStr}`),
    staleTime: 5 * 60 * 1000,
  });
}

// ---------------------------------------------------------------------------
// Critical Facilities CRUD & Verification
// ---------------------------------------------------------------------------

export interface FacilityListFilters {
  q?: string;
  facility_type?: string;
  verification_status?: "unverified" | "verified" | "";
  within_region?: boolean;
  limit?: number;
  offset?: number;
}

export function useFacilities(filters?: FacilityListFilters) {
  const params = new URLSearchParams();
  params.set("limit", String(filters?.limit ?? 50));
  if (filters?.offset) {
    params.set("offset", String(filters.offset));
  }
  if (filters?.q?.trim()) {
    params.set("q", filters.q.trim());
  }
  if (filters?.facility_type) {
    params.set("facility_type", filters.facility_type);
  }
  if (filters?.verification_status) {
    params.set("verification_status", filters.verification_status);
  }
  if (filters?.within_region) {
    params.set("within_region", "true");
  }
  const qs = params.toString();
  return useQuery({
    queryKey: ["facilities", "list", qs],
    queryFn: () => apiFetchPaginated<FacilityItem>(`/api/v1/facilities?${qs}`),
    staleTime: 20 * 1000,
  });
}

export function useBulkVerifyFacilities() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: FacilityBulkVerifyPayload) =>
      apiFetch<FacilityBulkVerifyResult>("/api/v1/facilities/bulk-verify", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["facilities"] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });
}

export function useCreateFacility() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: FacilityCreatePayload) =>
      apiFetch<FacilityItem>("/api/v1/facilities", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["facilities"] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });
}

export function useUpdateFacility() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: FacilityUpdatePayload }) =>
      apiFetch<FacilityItem>(`/api/v1/facilities/${encodeURIComponent(id)}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["facilities"] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });
}

export function useVerifyFacility() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: FacilityVerifyPayload }) =>
      apiFetch<FacilityItem>(`/api/v1/facilities/${encodeURIComponent(id)}/verify`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["facilities"] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });
}

export function useDeactivateFacility() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, reason }: { id: string; reason?: string }) => {
      const qs = reason?.trim() ? `?reason=${encodeURIComponent(reason.trim())}` : "";
      return apiFetch<FacilityDeleteResult>(`/api/v1/facilities/${encodeURIComponent(id)}${qs}`, {
        method: "DELETE",
      });
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["facilities"] });
      void qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });
}

// ---------------------------------------------------------------------------
// Admin Audit Logs
// ---------------------------------------------------------------------------

export interface AuditLogFilters {
  action?: string;
  entity_type?: string;
  limit?: number;
  offset?: number;
  enabled?: boolean;
}

export function useAuditLogs(filters?: AuditLogFilters) {
  const params = new URLSearchParams();
  params.set("limit", String(filters?.limit ?? 50));
  if (filters?.offset) {
    params.set("offset", String(filters.offset));
  }
  if (filters?.action) {
    params.set("action", filters.action);
  }
  if (filters?.entity_type) {
    params.set("entity_type", filters.entity_type);
  }
  const qs = params.toString();
  return useQuery({
    queryKey: ["audit-logs", qs],
    queryFn: () => apiFetchPaginated<AuditLogItem>(`/api/v1/audit-logs?${qs}`),
    enabled: filters?.enabled ?? true,
    staleTime: 15 * 1000,
    retry: false,
  });
}

// ---------------------------------------------------------------------------
// Admin Users Management (FR-01)
// ---------------------------------------------------------------------------

export function useUsers(enabled = true) {
  return useQuery({
    queryKey: ["users", "list"],
    queryFn: () => apiFetchPaginated<UserSummaryItem>("/api/v1/users?limit=200"),
    enabled,
    staleTime: 15 * 1000,
    retry: false,
  });
}

export function useCreateUser() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: UserCreatePayload) =>
      apiFetch<UserSummaryItem>("/api/v1/users", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["users"] });
      void qc.invalidateQueries({ queryKey: ["audit-logs"] });
    },
  });
}

export function useUpdateUser() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: UserUpdatePayload }) =>
      apiFetch<UserSummaryItem>(`/api/v1/users/${encodeURIComponent(id)}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["users"] });
      void qc.invalidateQueries({ queryKey: ["audit-logs"] });
    },
  });
}

// ---------------------------------------------------------------------------
// FR-17 Tier C: 2D Hydrodynamic Flood Scenarios
// ---------------------------------------------------------------------------

export function useScenarios() {
  return useQuery<ScenarioListData>({
    queryKey: ["scenarios", "list"],
    queryFn: () => apiFetch<ScenarioListData>("/api/v1/scenarios"),
    staleTime: 30 * 1000,
  });
}

export function useScenarioDetail(slug: string | null) {
  return useQuery<ScenarioDetailData>({
    queryKey: ["scenarios", "detail", slug],
    queryFn: () => apiFetch<ScenarioDetailData>(`/api/v1/scenarios/${encodeURIComponent(slug!)}`),
    enabled: Boolean(slug),
    staleTime: 30 * 1000,
  });
}

export function useScenarioPointQuery(
  slug: string | null,
  point: { lon: number; lat: number } | null,
  frameIndex: number | null,
) {
  return useQuery<ScenarioPointQueryData>({
    queryKey: [
      "scenarios",
      "point",
      slug,
      point ? point.lon.toFixed(5) : null,
      point ? point.lat.toFixed(5) : null,
      frameIndex,
    ],
    queryFn: () => {
      const params = new URLSearchParams({
        lon: String(point!.lon),
        lat: String(point!.lat),
      });
      if (frameIndex !== null) {
        params.set("frame_index", String(frameIndex));
      }
      return apiFetch<ScenarioPointQueryData>(
        `/api/v1/scenarios/${encodeURIComponent(slug!)}/point?${params.toString()}`,
      );
    },
    enabled: Boolean(slug && point),
    staleTime: 15 * 1000,
    retry: false,
  });
}

export function useScenarioComparison(
  targetSlug: string | null,
  baselineSlug: string | null,
) {
  return useQuery<ScenarioComparisonData>({
    queryKey: ["scenarios", "compare", targetSlug, baselineSlug],
    queryFn: () =>
      apiFetch<ScenarioComparisonData>(
        `/api/v1/scenarios/${encodeURIComponent(targetSlug!)}/compare?baseline=${encodeURIComponent(baselineSlug!)}`,
      ),
    enabled: Boolean(targetSlug && baselineSlug && targetSlug !== baselineSlug),
    staleTime: 60 * 1000,
    retry: false,
  });
}

// ---------------------------------------------------------------------------
// Real-time 7-day Weather & Rainfall Forecast (Official BMKG + Open-Meteo)
// ---------------------------------------------------------------------------

export function useWeatherForecast(stationId: string) {
  return useQuery<WeatherForecastData>({
    queryKey: ["rainfall", "forecast", stationId],
    queryFn: () =>
      apiFetch<WeatherForecastData>(
        `/api/v1/rainfall/forecast?station=${encodeURIComponent(stationId)}`,
      ),
    staleTime: 10 * 60 * 1000,
    retry: 1,
  });
}

export function useWeatherForecastSummary() {
  return useQuery<WeatherOverviewSummaryData>({
    queryKey: ["rainfall", "forecast", "summary"],
    queryFn: () => apiFetch<WeatherOverviewSummaryData>("/api/v1/rainfall/forecast/summary"),
    staleTime: 10 * 60 * 1000,
    retry: 1,
  });
}
