import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiProblemError, apiFetch, apiFetchPaginated } from "@/lib/api/client";
import type {
  AreaSummary,
  AuthUser,
  DatasetDetail,
  DatasetSummary,
  FloodEventCreatePayload,
  FloodEventCreateResult,
  FloodEventItem,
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
  VillageRankingItem,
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
  district_id?: string;
  sort_by: "buildings" | "population" | "facilities" | "hotspot_area" | "hotspot_count";
  limit?: number;
  offset?: number;
}) {
  const params = new URLSearchParams();
  params.set("land_scope", filters.land_scope);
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

export function useFloodEvents() {
  return useQuery({
    queryKey: ["flood-events", "list"],
    queryFn: () => apiFetchPaginated<FloodEventItem>("/api/v1/flood-events?limit=100"),
    staleTime: 30 * 1000,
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
