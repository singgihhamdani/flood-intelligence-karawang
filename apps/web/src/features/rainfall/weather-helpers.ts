import type { WeatherCategory, WeatherHourlyPoint } from "@/lib/api/types";

export type WeatherChartTab = "precipitation" | "temperature" | "wind";

const SHORT_DAY_ID: Record<number, string> = {
  0: "Min",
  1: "Sen",
  2: "Sel",
  3: "Rab",
  4: "Kam",
  5: "Jum",
  6: "Sab",
};

const FULL_DAY_ID: Record<number, string> = {
  0: "Minggu",
  1: "Senin",
  2: "Selasa",
  3: "Rabu",
  4: "Kamis",
  5: "Jumat",
  6: "Sabtu",
};

export function formatShortDayId(isoDate: string): string {
  const parts = isoDate.split("-").map(Number);
  if (parts.length !== 3 || parts.some((n) => !Number.isFinite(n))) {
    return isoDate;
  }
  const dt = new Date(Date.UTC(parts[0]!, parts[1]! - 1, parts[2]!));
  return SHORT_DAY_ID[dt.getUTCDay()] ?? isoDate;
}

export function formatFullDayDateId(isoDate: string): string {
  const parts = isoDate.split("-").map(Number);
  if (parts.length !== 3 || parts.some((n) => !Number.isFinite(n))) {
    return isoDate;
  }
  const dt = new Date(Date.UTC(parts[0]!, parts[1]! - 1, parts[2]!));
  const dayName = FULL_DAY_ID[dt.getUTCDay()] ?? "";
  const formatted = new Intl.DateTimeFormat("id-ID", {
    timeZone: "UTC",
    day: "numeric",
    month: "short",
    year: "numeric",
  }).format(dt);
  return dayName ? `${dayName}, ${formatted}` : formatted;
}

export function extractHourLabel(isoLocalTime: string): string {
  // Input format: "2026-12-27T15:00" or "2026-12-27 15:00:00"
  const match = isoLocalTime.match(/[T ](\d{2}):(\d{2})/);
  if (!match) {
    return isoLocalTime;
  }
  return `${match[1]}.${match[2]}`;
}

export function filterHourlyByDate(
  hourly: WeatherHourlyPoint[],
  isoDate: string | null,
): WeatherHourlyPoint[] {
  if (!isoDate) {
    return hourly.slice(0, 24);
  }
  const matched = hourly.filter((pt) => pt.time.startsWith(isoDate));
  return matched.length > 0 ? matched : hourly.slice(0, 24);
}

export function classifyRain24hTone(rainClass: string): string {
  switch (rainClass) {
    case "very_heavy":
      return "border-rose-300 bg-rose-50 text-rose-900";
    case "heavy":
      return "border-orange-300 bg-orange-50 text-orange-900";
    case "moderate":
      return "border-amber-300 bg-amber-50 text-amber-950";
    case "light":
      return "border-sky-200 bg-sky-50 text-sky-900";
    default:
      return "border-slate-200 bg-slate-50 text-slate-700";
  }
}

export function getWeatherCategoryColor(category: WeatherCategory): string {
  switch (category) {
    case "clear":
      return "text-amber-500";
    case "partly_cloudy":
      return "text-amber-500";
    case "cloudy":
    case "fog":
      return "text-slate-500";
    case "drizzle":
      return "text-sky-600";
    case "rain":
      return "text-blue-600";
    case "heavy_rain":
      return "text-blue-800";
    case "thunderstorm":
      return "text-indigo-700";
  }
}
