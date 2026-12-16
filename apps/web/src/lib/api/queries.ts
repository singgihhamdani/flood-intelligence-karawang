import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiProblemError, apiFetch, apiFetchPaginated } from "@/lib/api/client";
import type {
  AreaSummary,
  AuthUser,
  DatasetDetail,
  DatasetSummary,
  LayerRegistryData,
  OverviewData,
  RegionCurrent,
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
