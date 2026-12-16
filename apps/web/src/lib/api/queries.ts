import { useQuery } from "@tanstack/react-query";

import { apiFetch } from "@/lib/api/client";
import type { LayerRegistryData, OverviewData, RegionCurrent } from "@/lib/api/types";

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
