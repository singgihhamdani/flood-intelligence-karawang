import type { FilterSpecification } from "maplibre-gl";

import type { FloodReplayMonth } from "@/lib/api/types";

export const FLOOD_EVENTS_LAYER_SLUG = "karawang-flood-events";

export type ReplayFilterMode = "single" | "cumulative";

const ID_MONTHS_LONG = [
  "Januari",
  "Februari",
  "Maret",
  "April",
  "Mei",
  "Juni",
  "Juli",
  "Agustus",
  "September",
  "Oktober",
  "November",
  "Desember",
] as const;

const ID_MONTHS_SHORT = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "Mei",
  "Jun",
  "Jul",
  "Agu",
  "Sep",
  "Okt",
  "Nov",
  "Des",
] as const;

export function formatReplayMonthLong(ym: string | null | undefined): string {
  if (!ym) {
    return "Semua periode";
  }
  const [yearStr, monthStr] = ym.split("-");
  const monthIdx = Number(monthStr) - 1;
  const monthName =
    Number.isInteger(monthIdx) && monthIdx >= 0 && monthIdx < ID_MONTHS_LONG.length
      ? ID_MONTHS_LONG[monthIdx]
      : null;
  if (!monthName || !yearStr) {
    return ym;
  }
  return `${monthName} ${yearStr}`;
}

export function formatReplayMonthShort(ym: string): string {
  const [yearStr, monthStr] = ym.split("-");
  const monthIdx = Number(monthStr) - 1;
  const monthName =
    Number.isInteger(monthIdx) && monthIdx >= 0 && monthIdx < ID_MONTHS_SHORT.length
      ? ID_MONTHS_SHORT[monthIdx]
      : null;
  if (!monthName || !yearStr) {
    return ym;
  }
  return `${monthName} ${yearStr.slice(-2)}`;
}

/**
 * Build a MapLibre filter expression for `karawang-flood-events` during FR-17 Tier B replay.
 * Returns `null` when replay is inactive or no month is selected (showing all events).
 */
export function buildFloodEventReplayFilter(
  active: boolean,
  month: string | null,
  mode: ReplayFilterMode,
): FilterSpecification | null {
  if (!active || !month) {
    return null;
  }
  if (mode === "cumulative") {
    return ["<=", ["coalesce", ["get", "event_month"], ""], month];
  }
  return ["==", ["coalesce", ["get", "event_month"], ""], month];
}

export interface CumulativeReplaySummary {
  eventCount: number;
  verifiedCount: number;
  preciseCount: number;
  monthCount: number;
}

export function computeCumulativeReplaySummary(
  frames: FloodReplayMonth[],
  upToMonth: string | null,
): CumulativeReplaySummary {
  let eventCount = 0;
  let verifiedCount = 0;
  let preciseCount = 0;
  let monthCount = 0;

  for (const frame of frames) {
    if (upToMonth && frame.month > upToMonth) {
      break;
    }
    eventCount += frame.event_count;
    verifiedCount += frame.verified_count;
    preciseCount += frame.precise_count;
    monthCount += 1;
  }

  return { eventCount, verifiedCount, preciseCount, monthCount };
}
