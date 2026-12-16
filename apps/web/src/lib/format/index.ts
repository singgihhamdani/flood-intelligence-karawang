import { TZDate } from "@date-fns/tz";
import { format } from "date-fns";
import { id as idLocale } from "date-fns/locale";

export const APP_TIMEZONE = "Asia/Jakarta";

/**
 * Format an ISO-8601 UTC timestamp in WIB (Asia/Jakarta, UTC+7) per ADR-013.
 */
export function formatWibDateTime(isoInput: string | Date | null | undefined): string {
  if (!isoInput) {
    return "Belum tersedia";
  }
  const parsed = typeof isoInput === "string" ? new Date(isoInput) : isoInput;
  if (Number.isNaN(parsed.getTime())) {
    return "Waktu tidak valid";
  }
  const wibDate = new TZDate(parsed, APP_TIMEZONE);
  return `${format(wibDate, "dd MMM yyyy, HH:mm", { locale: idLocale })} WIB`;
}

export function formatWibDate(isoInput: string | Date | null | undefined): string {
  if (!isoInput) {
    return "Belum tersedia";
  }
  const parsed = typeof isoInput === "string" ? new Date(isoInput) : isoInput;
  if (Number.isNaN(parsed.getTime())) {
    return "Tanggal tidak valid";
  }
  const wibDate = new TZDate(parsed, APP_TIMEZONE);
  return format(wibDate, "dd MMM yyyy", { locale: idLocale });
}

export function formatNumberId(
  value: number | null | undefined,
  maximumFractionDigits = 2,
): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  return new Intl.NumberFormat("id-ID", {
    maximumFractionDigits,
  }).format(value);
}

export function formatValueWithUnit(
  value: number | null | undefined,
  unit?: string | null,
  maximumFractionDigits = 2,
): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "Data belum tersedia";
  }
  const formatted = formatNumberId(value, maximumFractionDigits);
  return unit ? `${formatted} ${unit}` : formatted;
}
