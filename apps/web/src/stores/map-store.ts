import { create } from "zustand";

import {
  ALL_FACILITY_CATEGORIES_ENABLED,
  CRITICAL_FACILITIES_LAYER_SLUG,
  DEFAULT_FACILITY_CATEGORIES,
  type FacilityCategoryId,
} from "@/features/map/facility-filters";
import {
  FLOOD_EVENTS_LAYER_SLUG,
  type ReplayFilterMode,
} from "@/features/map/replay-filters";
import type { MapLayer } from "@/lib/api/types";

export type BasemapId = "openfreemap-positron" | "openfreemap-bright" | "osm-raster";
export type CameraPresetId =
  "karawang" | "citarum" | "pesisir_utara" | "koridor_citarum" | "oblique" | "topdown";

export interface InspectedFeature {
  layerSlug: string;
  layerName: string;
  properties: Record<string, unknown>;
  lngLat?: [number, number];
  geometry?: {
    type: string;
    coordinates?: unknown;
    geometries?: unknown;
  } | null;
}

export interface MapViewCommand {
  id: number;
  bbox?: [number, number, number, number];
  center?: [number, number];
  zoom?: number;
  pitch?: number;
  bearing?: number;
  label?: string;
}

export type MapInteractionMode =
  | { kind: "inspect" }
  | { kind: "create_facility"; pickedLngLat: [number, number] | null }
  | { kind: "move_facility"; facilityId: string; pickedLngLat: [number, number] }
  | { kind: "create_flood_event"; pickedLngLat: [number, number] | null }
  | { kind: "move_flood_event"; eventId: string; pickedLngLat: [number, number] };

export interface PendingFocusTarget {
  layerSlug: string;
  featureId: string;
}

export interface MapStoreState {
  basemapId: BasemapId;
  visibleLayers: Record<string, boolean>;
  layerOpacities: Record<string, number>;
  selectedLayerSlug: string | null;
  inspectedFeature: InspectedFeature | null;
  is3dMode: boolean;
  terrainExaggeration: number;
  show3dBuildings: boolean;
  activePreset: CameraPresetId;
  webglSupported: boolean;
  webgl3dFallbackReason: string | null;
  webgl3dOverride: boolean;
  webgl3dBannerDismissed: boolean;
  layerLoadErrors: Record<string, string>;
  leftPanelOpen: boolean;
  rightPanelOpen: boolean;
  rightPanelTab: "metadata" | "inspector";
  viewCommand: MapViewCommand | null;
  facilityCategories: Record<FacilityCategoryId, boolean>;
  facilityWithinRegionOnly: boolean;
  layerDataRevisions: Record<string, number>;
  mapInteractionMode: MapInteractionMode;
  pendingFocusTarget: PendingFocusTarget | null;
  replayActive: boolean;
  replayMonth: string | null;
  replayMode: ReplayFilterMode;
  replayPlaying: boolean;
  replaySpeedMs: number;

  setBasemap: (basemapId: BasemapId) => void;
  syncFromRegistry: (layers: MapLayer[]) => void;
  toggleLayer: (slug: string, visible?: boolean) => void;
  setLayerOpacity: (slug: string, opacity: number) => void;
  toggleFacilityCategory: (category: FacilityCategoryId, enabled?: boolean) => void;
  setAllFacilityCategories: (enabled: boolean) => void;
  setFacilityWithinRegionOnly: (withinOnly: boolean) => void;
  selectLayer: (slug: string | null) => void;
  setInspectedFeature: (feature: InspectedFeature | null) => void;
  set3dMode: (enabled: boolean, opts?: { fromUser?: boolean }) => void;
  setTerrainExaggeration: (value: number) => void;
  setShow3dBuildings: (enabled: boolean) => void;
  setWebgl3dFallback: (opts: {
    supported: boolean;
    reason: string | null;
    forceTo2d?: boolean;
  }) => void;
  allowWebgl3dOverride: () => void;
  dismissWebgl3dBanner: () => void;
  setLayerLoadError: (slug: string, message: string | null) => void;
  setLeftPanelOpen: (open: boolean) => void;
  setRightPanelOpen: (open: boolean) => void;
  setRightPanelTab: (tab: "metadata" | "inspector") => void;
  requestView: (command: Omit<MapViewCommand, "id">, preset?: CameraPresetId) => void;
  bumpLayerRevision: (slug: string) => void;
  startCreateFacility: () => void;
  startMoveFacility: (facilityId: string, initialLngLat: [number, number]) => void;
  startCreateFloodEvent: () => void;
  startMoveFloodEvent: (eventId: string, initialLngLat: [number, number]) => void;
  setPickedLngLat: (lngLat: [number, number]) => void;
  setPendingFocusTarget: (target: PendingFocusTarget | null) => void;
  openReplay: (initialMonth?: string | null) => void;
  closeReplay: () => void;
  setReplayMonth: (month: string | null) => void;
  setReplayMode: (mode: ReplayFilterMode) => void;
  setReplayPlaying: (playing: boolean) => void;
  setReplaySpeedMs: (ms: number) => void;
  cancelMapInteraction: () => void;
  resetState: () => void;
}

let nextCommandId = 1;

const INITIAL_DATA_STATE = {
  basemapId: "openfreemap-positron" as BasemapId,
  visibleLayers: {} as Record<string, boolean>,
  layerOpacities: {} as Record<string, number>,
  selectedLayerSlug: null as string | null,
  inspectedFeature: null as InspectedFeature | null,
  is3dMode: false,
  terrainExaggeration: 1.5,
  show3dBuildings: true,
  activePreset: "karawang" as CameraPresetId,
  webglSupported: true,
  webgl3dFallbackReason: null as string | null,
  webgl3dOverride: false,
  webgl3dBannerDismissed: false,
  layerLoadErrors: {} as Record<string, string>,
  leftPanelOpen: true,
  rightPanelOpen: false,
  rightPanelTab: "metadata" as "metadata" | "inspector",
  viewCommand: null as MapViewCommand | null,
  facilityCategories: { ...DEFAULT_FACILITY_CATEGORIES },
  facilityWithinRegionOnly: true,
  layerDataRevisions: {} as Record<string, number>,
  mapInteractionMode: { kind: "inspect" } as MapInteractionMode,
  pendingFocusTarget: null as PendingFocusTarget | null,
  replayActive: false,
  replayMonth: null as string | null,
  replayMode: "single" as ReplayFilterMode,
  replayPlaying: false,
  replaySpeedMs: 1600,
};

export const useMapStore = create<MapStoreState>((set) => ({
  ...INITIAL_DATA_STATE,

  setBasemap: (basemapId) => set({ basemapId }),

  syncFromRegistry: (layers) =>
    set((state) => {
      const nextVisible = { ...state.visibleLayers };
      const nextOpacities = { ...state.layerOpacities };
      for (const layer of layers) {
        if (nextVisible[layer.slug] === undefined) {
          nextVisible[layer.slug] = layer.status === "available" && layer.default_visible;
        }
        if (nextOpacities[layer.slug] === undefined) {
          nextOpacities[layer.slug] = layer.default_opacity;
        }
      }
      return {
        visibleLayers: nextVisible,
        layerOpacities: nextOpacities,
      };
    }),

  toggleLayer: (slug, visible) =>
    set((state) => {
      const current = Boolean(state.visibleLayers[slug]);
      return {
        visibleLayers: {
          ...state.visibleLayers,
          [slug]: visible ?? !current,
        },
      };
    }),

  setLayerOpacity: (slug, opacity) =>
    set((state) => ({
      layerOpacities: {
        ...state.layerOpacities,
        [slug]: Math.min(1, Math.max(0, opacity)),
      },
    })),

  toggleFacilityCategory: (category, enabled) =>
    set((state) => ({
      facilityCategories: {
        ...state.facilityCategories,
        [category]: enabled ?? !state.facilityCategories[category],
      },
    })),

  setAllFacilityCategories: (enabled) =>
    set({
      facilityCategories: enabled
        ? { ...ALL_FACILITY_CATEGORIES_ENABLED }
        : { ...DEFAULT_FACILITY_CATEGORIES },
    }),

  setFacilityWithinRegionOnly: (withinOnly) => set({ facilityWithinRegionOnly: withinOnly }),

  selectLayer: (slug) =>
    set((state) => ({
      selectedLayerSlug: slug,
      rightPanelOpen: slug !== null ? true : state.rightPanelOpen,
      rightPanelTab: slug !== null ? "metadata" : state.rightPanelTab,
    })),

  setInspectedFeature: (feature) =>
    set((state) => ({
      inspectedFeature: feature,
      rightPanelOpen: feature !== null ? true : state.rightPanelOpen,
      rightPanelTab: feature !== null ? "inspector" : state.rightPanelTab,
      mapInteractionMode: feature !== null ? { kind: "inspect" } : state.mapInteractionMode,
    })),

  set3dMode: (enabled, opts) =>
    set((state) => {
      if (enabled && !state.webglSupported) {
        return {};
      }
      if (enabled && state.webgl3dFallbackReason && !state.webgl3dOverride && !opts?.fromUser) {
        return {
          is3dMode: false,
          webgl3dBannerDismissed: false,
        };
      }
      return {
        is3dMode: enabled,
        webgl3dOverride: enabled && state.webgl3dFallbackReason ? true : state.webgl3dOverride,
        activePreset: enabled ? "oblique" : "topdown",
        viewCommand: {
          id: nextCommandId++,
          pitch: enabled ? 52 : 0,
          bearing: enabled ? -18 : 0,
          label: enabled ? "Mode 3D (miring)" : "Mode 2D (dari atas)",
        },
      };
    }),

  setTerrainExaggeration: (value) =>
    set({
      terrainExaggeration: Math.min(3, Math.max(1, Number(value.toFixed(1)))),
    }),

  setShow3dBuildings: (enabled) => set({ show3dBuildings: enabled }),

  setWebgl3dFallback: ({ supported, reason, forceTo2d }) =>
    set((state) => {
      const shouldDropTo2d = Boolean(reason) && (!supported || forceTo2d || state.is3dMode);
      return {
        webglSupported: supported,
        webgl3dFallbackReason: reason,
        webgl3dOverride: forceTo2d ? false : state.webgl3dOverride,
        webgl3dBannerDismissed: reason ? false : state.webgl3dBannerDismissed,
        ...(shouldDropTo2d
          ? {
              is3dMode: false,
              activePreset: "topdown" as CameraPresetId,
              viewCommand: {
                id: nextCommandId++,
                pitch: 0,
                bearing: 0,
                label: "Fallback 2D (WebGL terbatas)",
              },
            }
          : {}),
      };
    }),

  allowWebgl3dOverride: () =>
    set((state) => {
      if (!state.webglSupported) {
        return {};
      }
      return {
        webgl3dOverride: true,
        webgl3dBannerDismissed: true,
        is3dMode: true,
        activePreset: "oblique",
        viewCommand: {
          id: nextCommandId++,
          pitch: 52,
          bearing: -18,
          label: "Mode 3D (dipaksa pengguna)",
        },
      };
    }),

  dismissWebgl3dBanner: () => set({ webgl3dBannerDismissed: true }),

  setLayerLoadError: (slug, message) =>
    set((state) => {
      const next = { ...state.layerLoadErrors };
      if (message === null) {
        delete next[slug];
      } else {
        next[slug] = message;
      }
      return { layerLoadErrors: next };
    }),

  setLeftPanelOpen: (open) => set({ leftPanelOpen: open }),
  setRightPanelOpen: (open) => set({ rightPanelOpen: open }),
  setRightPanelTab: (tab) => set({ rightPanelTab: tab }),

  requestView: (command, preset) =>
    set((state) => ({
      activePreset: preset ?? state.activePreset,
      viewCommand: { ...command, id: nextCommandId++ },
    })),

  bumpLayerRevision: (slug) =>
    set((state) => ({
      layerDataRevisions: {
        ...state.layerDataRevisions,
        [slug]: (state.layerDataRevisions[slug] ?? 0) + 1,
      },
    })),

  startCreateFacility: () =>
    set((state) => ({
      visibleLayers: {
        ...state.visibleLayers,
        [CRITICAL_FACILITIES_LAYER_SLUG]: true,
      },
      inspectedFeature: null,
      rightPanelOpen: true,
      rightPanelTab: "inspector",
      mapInteractionMode: { kind: "create_facility", pickedLngLat: null },
    })),

  startMoveFacility: (facilityId, initialLngLat) =>
    set({
      mapInteractionMode: { kind: "move_facility", facilityId, pickedLngLat: initialLngLat },
    }),

  startCreateFloodEvent: () =>
    set((state) => ({
      visibleLayers: {
        ...state.visibleLayers,
        "karawang-flood-events": true,
      },
      inspectedFeature: null,
      rightPanelOpen: true,
      rightPanelTab: "inspector",
      mapInteractionMode: { kind: "create_flood_event", pickedLngLat: null },
    })),

  startMoveFloodEvent: (eventId, initialLngLat) =>
    set({
      mapInteractionMode: { kind: "move_flood_event", eventId, pickedLngLat: initialLngLat },
    }),

  setPickedLngLat: (lngLat) =>
    set((state) => {
      if (state.mapInteractionMode.kind === "create_facility") {
        return {
          mapInteractionMode: { kind: "create_facility", pickedLngLat: lngLat },
        };
      }
      if (state.mapInteractionMode.kind === "move_facility") {
        return {
          mapInteractionMode: {
            ...state.mapInteractionMode,
            pickedLngLat: lngLat,
          },
        };
      }
      if (state.mapInteractionMode.kind === "create_flood_event") {
        return {
          mapInteractionMode: { kind: "create_flood_event", pickedLngLat: lngLat },
        };
      }
      if (state.mapInteractionMode.kind === "move_flood_event") {
        return {
          mapInteractionMode: {
            ...state.mapInteractionMode,
            pickedLngLat: lngLat,
          },
        };
      }
      return {};
    }),

  setPendingFocusTarget: (target) => set({ pendingFocusTarget: target }),

  openReplay: (initialMonth) =>
    set((state) => ({
      replayActive: true,
      replayPlaying: false,
      replayMonth: initialMonth !== undefined ? initialMonth : state.replayMonth,
      visibleLayers: {
        ...state.visibleLayers,
        [FLOOD_EVENTS_LAYER_SLUG]: true,
      },
    })),

  closeReplay: () =>
    set({
      replayActive: false,
      replayPlaying: false,
    }),

  setReplayMonth: (month) => set({ replayMonth: month }),

  setReplayMode: (mode) => set({ replayMode: mode }),

  setReplayPlaying: (playing) => set({ replayPlaying: playing }),

  setReplaySpeedMs: (ms) => set({ replaySpeedMs: ms }),

  cancelMapInteraction: () => set({ mapInteractionMode: { kind: "inspect" } }),

  resetState: () =>
    set({
      ...INITIAL_DATA_STATE,
      facilityCategories: { ...DEFAULT_FACILITY_CATEGORIES },
      layerDataRevisions: {},
      mapInteractionMode: { kind: "inspect" },
      pendingFocusTarget: null,
    }),
}));
