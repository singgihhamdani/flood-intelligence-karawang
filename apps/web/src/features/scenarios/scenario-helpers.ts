import type {
  ScenarioCalibrationStatus,
  ScenarioCategory,
  ScenarioDetailData,
  ScenarioEngineType,
  ScenarioHazardClass,
} from "@/lib/api/types";

export type ScenarioDisplayVariable = "depth" | "velocity";
export type ScenarioTimeMode = "max" | "frame";

export interface ResolvedTileLayer {
  tileUrl: string | null;
  effectiveVariable: ScenarioDisplayVariable;
  fallbackNotice: string | null;
  label: string;
}

export function formatEngineLabel(engine: ScenarioEngineType): string {
  switch (engine) {
    case "sfincs":
      return "Deltares SFINCS";
    case "hec_ras_2d":
      return "HEC-RAS 2D";
    case "anuga":
      return "ANUGA 2D";
    default:
      return "Solver 2D Lainnya";
  }
}

export function formatCategoryLabel(category: ScenarioCategory): string {
  switch (category) {
    case "historical_event":
      return "Kejadian Historis";
    case "design_return_period":
      return "Kala Ulang Desain";
    case "compound_flooding":
      return "Banjir Majemuk (Hujan + Pasang)";
    case "intervention_test":
      return "Uji Skenario Intervensi";
    case "exploratory_prototype":
      return "Pilot Eksplorasi";
  }
}

export function getCalibrationBadgeMeta(
  status: ScenarioCalibrationStatus,
  isOperational: boolean,
): { label: string; className: string; shortNote: string } {
  if (status === "calibrated_validated" && isOperational) {
    return {
      label: "Terkalibrasi & Tervalidasi",
      className: "border-emerald-200 bg-emerald-50 text-emerald-900",
      shortNote: "Memenuhi ambang validasi teknis internal.",
    };
  }
  if (status === "partially_calibrated") {
    return {
      label: "Kalibrasi Parsial (Non-Operasional)",
      className: "border-amber-300 bg-amber-50 text-amber-950",
      shortNote: "Untuk perbandingan relatif; belum untuk keputusan operasional.",
    };
  }
  return {
    label: "Belum Terkalibrasi (Non-Operasional)",
    className: "border-amber-300 bg-amber-50 text-amber-950",
    shortNote: "Simulasi eksplorasi berbasis data terbuka tanpa debit/TMA resmi BBWS.",
  };
}

export function getHazardBadgeClass(hazard: ScenarioHazardClass): string {
  switch (hazard) {
    case "extreme":
      return "border-rose-300 bg-rose-50 text-rose-900";
    case "high":
      return "border-orange-300 bg-orange-50 text-orange-900";
    case "moderate":
      return "border-amber-300 bg-amber-50 text-amber-950";
    case "low":
      return "border-sky-300 bg-sky-50 text-sky-900";
    default:
      return "border-slate-200 bg-slate-100 text-slate-700";
  }
}

export function formatNumberId(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "N/A";
  }
  return new Intl.NumberFormat("id-ID", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(value);
}

export function formatDepthMeters(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "0,00 m";
  }
  return `${formatNumberId(value, 2)} m`;
}

export function formatVelocityMs(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "Tidak tersedia";
  }
  return `${formatNumberId(value, 2)} m/s`;
}

export function formatAreaHa(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "0,0 ha";
  }
  return `${formatNumberId(value, 1)} ha`;
}

export function formatWibDateTime(iso: string | null | undefined): string {
  if (!iso) {
    return "-";
  }
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) {
    return iso;
  }
  return (
    new Intl.DateTimeFormat("id-ID", {
      timeZone: "Asia/Jakarta",
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    }).format(dt) + " WIB"
  );
}

export function resolveScenarioTileLayer(
  scenario: ScenarioDetailData | undefined,
  timeMode: ScenarioTimeMode,
  frameIndex: number,
  variable: ScenarioDisplayVariable,
): ResolvedTileLayer {
  if (!scenario) {
    return {
      tileUrl: null,
      effectiveVariable: variable,
      fallbackNotice: null,
      label: "Belum ada skenario terpilih",
    };
  }

  if (timeMode === "frame" && scenario.frames.length > 0) {
    const clampedIdx = Math.max(0, Math.min(frameIndex, scenario.frames.length - 1));
    const frame = scenario.frames[clampedIdx]!;
    if (variable === "velocity") {
      if (frame.velocity_tile_url) {
        return {
          tileUrl: frame.velocity_tile_url,
          effectiveVariable: "velocity",
          fallbackNotice: null,
          label: `Kecepatan aliran t+${formatNumberId(frame.offset_hours, 0)} jam`,
        };
      }
      return {
        tileUrl: frame.depth_tile_url,
        effectiveVariable: "depth",
        fallbackNotice:
          "Raster kecepatan per langkah waktu tidak diekspor pada simulasi ini; menampilkan kedalaman air pada langkah waktu terpilih.",
        label: `Kedalaman genangan t+${formatNumberId(frame.offset_hours, 0)} jam`,
      };
    }
    return {
      tileUrl: frame.depth_tile_url,
      effectiveVariable: "depth",
      fallbackNotice: null,
      label: `Kedalaman genangan t+${formatNumberId(frame.offset_hours, 0)} jam`,
    };
  }

  if (variable === "velocity") {
    if (scenario.max_velocity_tile_url) {
      return {
        tileUrl: scenario.max_velocity_tile_url,
        effectiveVariable: "velocity",
        fallbackNotice: null,
        label: "Kecepatan aliran puncak maksimum",
      };
    }
    return {
      tileUrl: scenario.max_depth_tile_url,
      effectiveVariable: "depth",
      fallbackNotice:
        "Skenario ini tidak menyertakan raster kecepatan puncak; menampilkan kedalaman maksimum.",
      label: "Kedalaman genangan maksimum",
    };
  }

  return {
    tileUrl: scenario.max_depth_tile_url,
    effectiveVariable: "depth",
    fallbackNotice: null,
    label: "Kedalaman genangan maksimum",
  };
}
