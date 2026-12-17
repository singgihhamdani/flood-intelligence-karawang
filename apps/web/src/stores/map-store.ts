import { create } from "zustand";

import type { MapLayer } from "@/lib/api/types";

export type BasemapId = "openfreemap-positron" | "openfreemap-bright" | "osm-raster";
export type CameraPresetId =
  "karawang" | "citarum" | "pesisir_utara" | "koridor_citarum" | "oblique" | "topdown";

export interface InspectedFeature {
  layerSlug: string;
  layerName: string;
  properties: Record<string, unknown>;
  lngLat?: [number, number];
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

  setBasemap: (basemapId: BasemapId) => void;
  syncFromRegistry: (layers: MapLayer[]) => void;
  toggleLayer: (slug: string, visible?: boolean) => void;
  setLayerOpacity: (slug: string, opacity: number) => void;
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

  resetState: () => set({ ...INITIAL_DATA_STATE }),
}));
