"use client";

import Link from "next/link";
import { ArrowRight, RotateCcw } from "lucide-react";

import { WeatherIcon } from "@/features/rainfall/weather-forecast-panel";
import { classifyRain24hTone } from "@/features/rainfall/weather-helpers";
import { useWeatherForecastSummary } from "@/lib/api/queries";
import { formatNumberId } from "@/lib/format";

export function OverviewWeatherCard() {
  const { data, isLoading, isError, refetch } = useWeatherForecastSummary();

  if (isLoading) {
    return (
      <section aria-label="Ringkasan prakiraan cuaca 24 jam">
        <div className="h-24 w-full animate-pulse rounded-lg border border-slate-200 bg-slate-100" />
      </section>
    );
  }

  if (isError || !data || data.stations.length === 0) {
    return (
      <section
        aria-label="Ringkasan prakiraan cuaca 24 jam"
        className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-4 py-3 text-xs text-slate-600"
      >
        <span>Prakiraan cuaca BMKG &amp; Open-Meteo sedang tidak dapat dihubungi.</span>
        <button
          type="button"
          onClick={() => void refetch()}
          className="inline-flex min-h-9 cursor-pointer items-center gap-1 rounded border border-slate-300 px-2.5 py-1 font-semibold text-slate-800 hover:bg-slate-50"
        >
          <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
          Coba lagi
        </button>
      </section>
    );
  }

  return (
    <section
      aria-label="Ringkasan prakiraan cuaca 24 jam"
      className="rounded-lg border border-slate-200 bg-white p-4"
    >
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="space-y-0.5">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-sm font-semibold text-slate-900">
              Prakiraan Cuaca &amp; Hujan 24 Jam (Hilir vs Hulu Citarum)
            </h2>
            <span className="rounded border border-emerald-200 bg-emerald-50 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-900">
              BMKG + Open-Meteo
            </span>
          </div>
          <p className="text-xs text-slate-500">
            Pantauan meteorologis real-time (bukan prediksi tinggi muka air otomatis).
          </p>
        </div>

        <Link
          href="/rainfall"
          className="inline-flex min-h-9 shrink-0 items-center gap-1.5 text-xs font-semibold text-blue-700 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600"
        >
          Lihat grafik 7 hari
          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
        </Link>
      </div>

      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        {data.stations.map((st) => (
          <div
            key={st.station_id}
            className="flex items-center justify-between gap-3 rounded-md border border-slate-200 bg-slate-50/70 px-3.5 py-2.5"
          >
            <div className="flex min-w-0 items-center gap-3">
              <WeatherIcon category={st.weather_category} className="h-8 w-8 shrink-0" />
              <div className="min-w-0">
                <p className="truncate text-xs font-semibold text-slate-900">
                  {st.station_name}{" "}
                  <span className="font-normal text-slate-500">· {st.role_label}</span>
                </p>
                <p className="mt-0.5 text-xs text-slate-700">
                  <strong className="tabular-nums text-slate-900">
                    {st.temp_c !== null ? `${formatNumberId(st.temp_c, 0)} °C` : "-"}
                  </strong>{" "}
                  · {st.weather_label}
                  {st.humidity_pct !== null ? ` · RH ${st.humidity_pct}%` : ""}
                </p>
              </div>
            </div>

            <div className="shrink-0 text-right">
              <span
                className={`inline-block rounded border px-2 py-0.5 text-[11px] font-semibold tabular-nums ${classifyRain24hTone(
                  st.rain_24h_class,
                )}`}
              >
                {st.rain_next_24h_mm !== null
                  ? `${formatNumberId(st.rain_next_24h_mm, 1)} mm / 24j`
                  : "N/A"}
              </span>
              <p className="mt-0.5 text-[11px] text-slate-500">
                {st.rain_24h_label}
                {st.max_prob_next_24h_pct !== null ? ` (${st.max_prob_next_24h_pct}%)` : ""}
              </p>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}
