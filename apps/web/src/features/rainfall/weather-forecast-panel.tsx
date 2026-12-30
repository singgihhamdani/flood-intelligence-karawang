"use client";

import { useMemo, useState } from "react";
import {
  ChevronDown,
  ChevronUp,
  Cloud,
  CloudDrizzle,
  CloudFog,
  CloudLightning,
  CloudRain,
  CloudSun,
  Droplets,
  RotateCcw,
  Sun,
  Thermometer,
  Wind,
} from "lucide-react";

import {
  extractHourLabel,
  filterHourlyByDate,
  formatFullDayDateId,
  formatShortDayId,
  getWeatherCategoryColor,
  type WeatherChartTab,
} from "@/features/rainfall/weather-helpers";
import { useWeatherForecast } from "@/lib/api/queries";
import type { WeatherCategory, WeatherHourlyPoint } from "@/lib/api/types";
import { formatNumberId } from "@/lib/format";

export function WeatherIcon({
  category,
  className = "h-5 w-5",
}: {
  category: WeatherCategory;
  className?: string;
}) {
  const tone = getWeatherCategoryColor(category);
  const cls = `${className} ${tone}`;
  switch (category) {
    case "clear":
      return <Sun className={cls} aria-hidden="true" />;
    case "partly_cloudy":
      return <CloudSun className={cls} aria-hidden="true" />;
    case "fog":
      return <CloudFog className={cls} aria-hidden="true" />;
    case "drizzle":
      return <CloudDrizzle className={cls} aria-hidden="true" />;
    case "rain":
    case "heavy_rain":
      return <CloudRain className={cls} aria-hidden="true" />;
    case "thunderstorm":
      return <CloudLightning className={cls} aria-hidden="true" />;
    default:
      return <Cloud className={cls} aria-hidden="true" />;
  }
}

function HourlyWeatherSvgChart({
  points,
  tab,
  activeIndex,
  onSelectIndex,
}: {
  points: WeatherHourlyPoint[];
  tab: WeatherChartTab;
  activeIndex: number;
  onSelectIndex: (idx: number) => void;
}) {
  if (points.length === 0) {
    return (
      <div className="flex h-40 items-center justify-center rounded-md border border-slate-200 bg-slate-50 text-xs text-slate-500">
        Data prakiraan per jam tidak tersedia untuk tanggal ini.
      </div>
    );
  }

  const width = 760;
  const height = 176;
  const padL = 38;
  const padR = 16;
  const padT = 22;
  const padB = 28;
  const innerW = width - padL - padR;
  const innerH = height - padT - padB;

  const values = points.map((pt) => {
    if (tab === "precipitation") {
      return pt.precipitation_mm ?? 0;
    }
    if (tab === "temperature") {
      return pt.temp_c ?? 0;
    }
    return pt.wind_speed_kmh ?? 0;
  });

  const minVal = tab === "temperature" ? Math.floor(Math.min(...values) - 2) : 0;
  const rawMax = Math.max(...values);
  const maxVal =
    tab === "precipitation"
      ? Math.max(5, Math.ceil(rawMax * 1.2))
      : tab === "temperature"
        ? Math.ceil(rawMax + 2)
        : Math.max(15, Math.ceil(rawMax * 1.2));
  const span = Math.max(1, maxVal - minVal);

  const stepX = points.length > 1 ? innerW / (points.length - 1) : innerW;
  const xFor = (i: number) => padL + i * stepX;
  const yFor = (v: number) => padT + innerH - ((v - minVal) / span) * innerH;

  const linePath = values
    .map((v, i) => `${i === 0 ? "M" : "L"}${xFor(i).toFixed(1)},${yFor(v).toFixed(1)}`)
    .join(" ");

  const areaPath =
    `${linePath} L${xFor(values.length - 1).toFixed(1)},${(padT + innerH).toFixed(1)} ` +
    `L${xFor(0).toFixed(1)},${(padT + innerH).toFixed(1)} Z`;

  const strokeColor =
    tab === "precipitation" ? "#1D4ED8" : tab === "temperature" ? "#D97706" : "#0D9488";
  const fillColor =
    tab === "precipitation"
      ? "rgba(29, 78, 216, 0.14)"
      : tab === "temperature"
        ? "rgba(217, 119, 6, 0.16)"
        : "rgba(13, 148, 136, 0.15)";

  const yTicks = [minVal, minVal + span / 2, maxVal];
  const safeIdx = Math.max(0, Math.min(activeIndex, points.length - 1));
  const activePt = points[safeIdx]!;

  return (
    <div className="space-y-2">
      {/* Exact readout strip for hovered/clicked hour */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs">
        <span className="font-semibold tabular-nums text-slate-900">
          Pukul {extractHourLabel(activePt.time)} WIB · {activePt.weather_label}
        </span>
        <div className="flex flex-wrap items-center gap-3 tabular-nums text-slate-700">
          <span>
            Hujan: <strong className="text-blue-700">{formatNumberId(activePt.precipitation_mm, 1)} mm/jam</strong>{" "}
            ({activePt.precipitation_prob_pct ?? 0}%)
          </span>
          <span>
            Suhu: <strong className="text-slate-900">{formatNumberId(activePt.temp_c, 1)} °C</strong>
          </span>
          <span>
            Angin: <strong className="text-slate-900">{formatNumberId(activePt.wind_speed_kmh, 1)} km/jam</strong>
          </span>
        </div>
      </div>

      <div className="w-full overflow-x-auto">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="h-44 w-full min-w-[560px] select-none"
          role="img"
          aria-label={`Grafik prakiraan per jam ${tab}`}
        >
          {/* Horizontal guide lines */}
          {yTicks.map((tick, tIdx) => {
            const ty = yFor(tick);
            return (
              <g key={tIdx}>
                <line
                  x1={padL}
                  y1={ty}
                  x2={width - padR}
                  y2={ty}
                  stroke="#E2E8F0"
                  strokeDasharray="3 3"
                />
                <text
                  x={padL - 6}
                  y={ty + 3.5}
                  textAnchor="end"
                  fontSize="10"
                  fill="#64748B"
                >
                  {tab === "precipitation" ? tick.toFixed(0) : Math.round(tick)}
                </text>
              </g>
            );
          })}

          {tab === "precipitation" ? (
            <>
              {/* Bar chart for hourly precipitation (mm/jam) + probability text above peaks */}
              {points.map((pt, i) => {
                const v = pt.precipitation_mm ?? 0;
                const cx = xFor(i);
                const barW = Math.max(8, Math.min(20, stepX * 0.62));
                const barH = Math.max(v > 0 ? 3 : 0, (v / span) * innerH);
                const by = padT + innerH - barH;
                const isSelected = i === safeIdx;
                return (
                  <g
                    key={pt.time}
                    className="cursor-pointer"
                    onMouseEnter={() => onSelectIndex(i)}
                    onClick={() => onSelectIndex(i)}
                  >
                    <rect
                      x={cx - stepX / 2}
                      y={padT}
                      width={Math.max(stepX, 16)}
                      height={innerH}
                      fill={isSelected ? "rgba(29, 78, 216, 0.06)" : "transparent"}
                    />
                    <rect
                      x={cx - barW / 2}
                      y={by}
                      width={barW}
                      height={barH}
                      rx={2}
                      fill={isSelected ? "#1E40AF" : "#3B82F6"}
                    />
                    {i % 3 === 0 && (
                      <text
                        x={cx}
                        y={Math.max(12, by - 5)}
                        textAnchor="middle"
                        fontSize="10"
                        fontWeight={isSelected ? "700" : "500"}
                        fill={isSelected ? "#1E3A8A" : "#475569"}
                      >
                        {pt.precipitation_prob_pct ?? 0}%
                      </text>
                    )}
                  </g>
                );
              })}
            </>
          ) : (
            <>
              <path d={areaPath} fill={fillColor} />
              <path d={linePath} fill="none" stroke={strokeColor} strokeWidth="2.4" />
              {points.map((pt, i) => {
                const v = values[i] ?? 0;
                const cx = xFor(i);
                const cy = yFor(v);
                const isSelected = i === safeIdx;
                return (
                  <g
                    key={pt.time}
                    className="cursor-pointer"
                    onMouseEnter={() => onSelectIndex(i)}
                    onClick={() => onSelectIndex(i)}
                  >
                    <rect
                      x={cx - stepX / 2}
                      y={padT}
                      width={Math.max(stepX, 16)}
                      height={innerH}
                      fill="transparent"
                    />
                    {(isSelected || i % 3 === 0) && (
                      <circle
                        cx={cx}
                        cy={cy}
                        r={isSelected ? 4.5 : 2.8}
                        fill={isSelected ? strokeColor : "#FFFFFF"}
                        stroke={strokeColor}
                        strokeWidth="2"
                      />
                    )}
                    {i % 3 === 0 && (
                      <text
                        x={cx}
                        y={Math.max(12, cy - 8)}
                        textAnchor="middle"
                        fontSize="10"
                        fontWeight={isSelected ? "700" : "500"}
                        fill={isSelected ? "#0F172A" : "#475569"}
                      >
                        {Math.round(v)}
                        {tab === "temperature" ? "°" : ""}
                      </text>
                    )}
                  </g>
                );
              })}
            </>
          )}

          {/* X-axis WIB hour ticks every 3 hours */}
          {points.map((pt, i) => {
            if (i % 3 !== 0) {
              return null;
            }
            return (
              <text
                key={`lbl-${pt.time}`}
                x={xFor(i)}
                y={height - 8}
                textAnchor="middle"
                fontSize="10"
                fill={i === safeIdx ? "#0F172A" : "#64748B"}
                fontWeight={i === safeIdx ? "700" : "400"}
              >
                {extractHourLabel(pt.time)}
              </text>
            );
          })}
        </svg>
      </div>
    </div>
  );
}

export function WeatherForecastPanel() {
  const [stationId, setStationId] = useState("karawang_barat");
  const [tab, setTab] = useState<WeatherChartTab>("precipitation");
  const [selectedDate, setSelectedDate] = useState<string | null>(null);
  const [activeHourIdx, setActiveHourIdx] = useState(0);
  const [showBmkgSlots, setShowBmkgSlots] = useState(false);

  const forecastQuery = useWeatherForecast(stationId);
  const data = forecastQuery.data;

  const effectiveDate = selectedDate ?? data?.daily[0]?.date ?? null;

  const dayHourly = useMemo(
    () => filterHourlyByDate(data?.hourly ?? [], effectiveDate),
    [data?.hourly, effectiveDate],
  );

  const handleStationChange = (nextId: string) => {
    setStationId(nextId);
    setSelectedDate(null);
    setActiveHourIdx(0);
  };

  if (forecastQuery.isLoading) {
    return (
      <section
        aria-label="Prakiraan cuaca dan hujan 7 hari"
        className="rounded-lg border border-slate-200 bg-white p-4 sm:p-5"
      >
        <div className="space-y-3">
          <div className="h-5 w-64 animate-pulse rounded bg-slate-200" />
          <div className="h-10 w-full animate-pulse rounded bg-slate-100" />
          <div className="h-44 w-full animate-pulse rounded bg-slate-100" />
        </div>
      </section>
    );
  }

  if (forecastQuery.isError || !data) {
    return (
      <section
        aria-label="Prakiraan cuaca dan hujan 7 hari"
        className="rounded-lg border border-slate-200 bg-white p-4"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-1">
            <h2 className="text-sm font-semibold text-slate-900">
              Prakiraan Cuaca &amp; Hujan 7 Hari sedang tidak dapat dimuat
            </h2>
            <p className="text-xs text-slate-600">
              Layanan eksternal BMKG / Open-Meteo tidak merespons. Data arsip historis CHIRPS di
              bawah tetap dapat digunakan normal.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void forecastQuery.refetch()}
            className="inline-flex min-h-10 cursor-pointer items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600"
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            Muat ulang prakiraan
          </button>
        </div>
      </section>
    );
  }

  const cur = data.current;
  const selectedDaily = data.daily.find((d) => d.date === effectiveDate) ?? data.daily[0] ?? null;

  return (
    <section
      aria-label="Prakiraan cuaca dan hujan 7 hari real-time"
      className="rounded-lg border border-slate-200 bg-white p-4 shadow-xs sm:p-5"
    >
      {/* Top Row: Title + Honest Source Badges + 5-Station Selector */}
      <div className="flex flex-col gap-3 border-b border-slate-200 pb-3.5">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h2 className="text-base font-bold text-slate-900">
              Prakiraan Cuaca &amp; Curah Hujan 7 Hari (Real-Time)
            </h2>
            <p className="text-xs text-slate-600">
              {data.station.name} · {data.station.role_label}
              {data.bmkg_location_label ? ` · BMKG: ${data.bmkg_location_label}` : ""}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
            <span
              className={`rounded border px-2 py-0.5 font-semibold ${
                data.bmkg_status === "ok"
                  ? "border-emerald-200 bg-emerald-50 text-emerald-900"
                  : "border-amber-200 bg-amber-50 text-amber-900"
              }`}
            >
              {data.bmkg_status === "ok" ? "BMKG Resmi Aktif" : "BMKG Tidak Tersedia"}
            </span>
            <span
              className={`rounded border px-2 py-0.5 font-semibold ${
                data.open_meteo_status === "ok"
                  ? "border-blue-200 bg-blue-50 text-blue-900"
                  : "border-amber-200 bg-amber-50 text-amber-900"
              }`}
            >
              {data.open_meteo_status === "ok"
                ? "Open-Meteo 7 Hari Aktif"
                : "Open-Meteo Tidak Tersedia"}
            </span>
          </div>
        </div>

        {/* 5 Hydrological Monitoring Station Switcher */}
        <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Pilih titik pantau cuaca">
          {data.stations.map((st) => {
            const active = st.id === data.station.id;
            return (
              <button
                key={st.id}
                type="button"
                aria-pressed={active}
                onClick={() => handleStationChange(st.id)}
                className={`min-h-9 cursor-pointer rounded-md px-2.5 py-1 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 ${
                  active
                    ? "bg-blue-700 text-white"
                    : "border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
                }`}
              >
                {st.short_name}
              </button>
            );
          })}
        </div>
      </div>

      {/* Current Conditions Hero Strip + Chart Variable Tabs */}
      <div className="mt-4 flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex flex-wrap items-center gap-4">
          <div className="flex items-center gap-3">
            <WeatherIcon
              category={cur?.weather_category ?? "cloudy"}
              className="h-11 w-11 shrink-0"
            />
            <div>
              <div className="flex items-baseline gap-1">
                <span className="text-3xl font-bold tabular-nums text-slate-900">
                  {cur?.temp_c !== null && cur?.temp_c !== undefined
                    ? formatNumberId(cur.temp_c, 0)
                    : "-"}
                </span>
                <span className="text-sm font-medium text-slate-500">°C</span>
              </div>
              <p className="text-xs font-semibold text-slate-800">
                {cur?.weather_label ?? "Tidak tersedia"}
              </p>
            </div>
          </div>

          <dl className="grid grid-cols-2 gap-x-5 gap-y-1 border-l border-slate-200 pl-4 text-xs sm:grid-cols-4">
            <div>
              <dt className="text-slate-500">Hujan 24 jam</dt>
              <dd className="font-bold tabular-nums text-blue-700">
                {cur?.rain_next_24h_mm !== null && cur?.rain_next_24h_mm !== undefined
                  ? `${formatNumberId(cur.rain_next_24h_mm, 1)} mm`
                  : "N/A"}
              </dd>
            </div>
            <div>
              <dt className="text-slate-500">Peluang maks</dt>
              <dd className="font-semibold tabular-nums text-slate-900">
                {cur?.max_prob_next_24h_pct !== null && cur?.max_prob_next_24h_pct !== undefined
                  ? `${cur.max_prob_next_24h_pct}%`
                  : "N/A"}
              </dd>
            </div>
            <div>
              <dt className="text-slate-500">Kelembapan</dt>
              <dd className="font-semibold tabular-nums text-slate-900">
                {cur?.humidity_pct !== null && cur?.humidity_pct !== undefined
                  ? `${cur.humidity_pct}%`
                  : "N/A"}
              </dd>
            </div>
            <div>
              <dt className="text-slate-500">Angin</dt>
              <dd className="font-semibold tabular-nums text-slate-900">
                {cur?.wind_speed_kmh !== null && cur?.wind_speed_kmh !== undefined
                  ? `${formatNumberId(cur.wind_speed_kmh, 1)} km/jam`
                  : "N/A"}
              </dd>
            </div>
          </dl>
        </div>

        {/* Chart Tabs: Presipitasi / Suhu / Angin */}
        <div
          className="flex flex-wrap items-center gap-1.5"
          role="group"
          aria-label="Pilih grafik cuaca per jam"
        >
          <button
            type="button"
            aria-pressed={tab === "precipitation"}
            onClick={() => setTab("precipitation")}
            className={`inline-flex min-h-9 cursor-pointer items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 ${
              tab === "precipitation"
                ? "bg-blue-700 text-white"
                : "border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
            }`}
          >
            <Droplets className="h-3.5 w-3.5" aria-hidden="true" />
            Presipitasi (mm)
          </button>
          <button
            type="button"
            aria-pressed={tab === "temperature"}
            onClick={() => setTab("temperature")}
            className={`inline-flex min-h-9 cursor-pointer items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 ${
              tab === "temperature"
                ? "bg-amber-600 text-white"
                : "border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
            }`}
          >
            <Thermometer className="h-3.5 w-3.5" aria-hidden="true" />
            Suhu (°C)
          </button>
          <button
            type="button"
            aria-pressed={tab === "wind"}
            onClick={() => setTab("wind")}
            className={`inline-flex min-h-9 cursor-pointer items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 ${
              tab === "wind"
                ? "bg-teal-700 text-white"
                : "border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
            }`}
          >
            <Wind className="h-3.5 w-3.5" aria-hidden="true" />
            Angin (km/jam)
          </button>
        </div>
      </div>

      {/* Selected Day Subtitle + Interactive Hourly SVG Chart */}
      <div className="mt-4 space-y-2">
        {selectedDaily && (
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
            <span>
              Grafik per jam WIB:{" "}
              <strong className="text-slate-900">{formatFullDayDateId(selectedDaily.date)}</strong>{" "}
              ({selectedDaily.weather_label})
            </span>
            <span className="tabular-nums">
              Total harian:{" "}
              <strong className="text-blue-700">
                {formatNumberId(selectedDaily.precipitation_sum_mm, 1)} mm
              </strong>{" "}
              · Peluang maks {selectedDaily.precipitation_prob_max_pct ?? 0}%
            </span>
          </div>
        )}

        <HourlyWeatherSvgChart
          points={dayHourly}
          tab={tab}
          activeIndex={activeHourIdx}
          onSelectIndex={setActiveHourIdx}
        />
      </div>

      {/* 7-Day Clickable Daily Forecast Strip */}
      {data.daily.length > 0 && (
        <div
          className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7"
          role="group"
          aria-label="Prakiraan harian 7 hari"
        >
          {data.daily.map((day) => {
            const isSelected = day.date === effectiveDate;
            return (
              <button
                key={day.date}
                type="button"
                aria-pressed={isSelected}
                onClick={() => {
                  setSelectedDate(day.date);
                  setActiveHourIdx(12);
                }}
                className={`flex min-h-24 cursor-pointer flex-col items-center justify-between rounded-lg border px-2 py-2.5 text-center transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 ${
                  isSelected
                    ? "border-blue-600 bg-blue-50/70"
                    : "border-slate-200 bg-slate-50/60 hover:bg-slate-100"
                }`}
              >
                <span className="text-xs font-semibold text-slate-900">
                  {formatShortDayId(day.date)}{" "}
                  <span className="font-normal text-slate-500">{day.date.slice(8, 10)}</span>
                </span>
                <WeatherIcon category={day.weather_category} className="my-1 h-6 w-6" />
                <div className="space-y-0.5 text-[11px] tabular-nums">
                  <div className="font-semibold text-slate-900">
                    {day.temp_max_c !== null ? `${Math.round(day.temp_max_c)}°` : "-"}{" "}
                    <span className="font-normal text-slate-500">
                      {day.temp_min_c !== null ? `${Math.round(day.temp_min_c)}°` : "-"}
                    </span>
                  </div>
                  <div className="font-medium text-blue-700">
                    {formatNumberId(day.precipitation_sum_mm, 1)} mm ·{" "}
                    {day.precipitation_prob_max_pct ?? 0}%
                  </div>
                </div>
              </button>
            );
          })}
        </div>
      )}

      {/* Collapsible Official BMKG 3-Hourly Table + Honest Attribution Footnote */}
      <div className="mt-4 border-t border-slate-200 pt-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-[11px] leading-relaxed text-slate-500">
            <strong className="font-semibold text-slate-700">Sumber:</strong>{" "}
            {data.source_attribution}. Prakiraan meteorologis (bukan prediksi otomatis tinggi muka
            air sungai).
          </p>
          {data.bmkg_slots.length > 0 && (
            <button
              type="button"
              onClick={() => setShowBmkgSlots((prev) => !prev)}
              aria-expanded={showBmkgSlots}
              className="inline-flex min-h-9 cursor-pointer items-center gap-1 rounded px-2 text-xs font-semibold text-blue-700 hover:bg-blue-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600"
            >
              <span>Rincian 3-Jaman Resmi BMKG ({data.bmkg_slots.length} slot)</span>
              {showBmkgSlots ? (
                <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
              )}
            </button>
          )}
        </div>

        {showBmkgSlots && data.bmkg_slots.length > 0 && (
          <div className="mt-2.5 overflow-x-auto rounded-md border border-slate-200">
            <table className="w-full min-w-[520px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-slate-600">
                  <th scope="col" className="px-3 py-2 font-semibold">
                    Waktu (WIB)
                  </th>
                  <th scope="col" className="px-3 py-2 font-semibold">
                    Kondisi BMKG
                  </th>
                  <th scope="col" className="px-3 py-2 text-right font-semibold">
                    Suhu
                  </th>
                  <th scope="col" className="px-3 py-2 text-right font-semibold">
                    Kelembapan
                  </th>
                  <th scope="col" className="px-3 py-2 text-right font-semibold">
                    Angin
                  </th>
                  <th scope="col" className="px-3 py-2 text-right font-semibold">
                    Tutupan Awan
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.bmkg_slots.slice(0, 12).map((slot) => (
                  <tr key={slot.local_datetime} className="hover:bg-slate-50">
                    <td className="px-3 py-1.5 font-mono text-[11px] tabular-nums text-slate-700">
                      {slot.local_datetime.slice(0, 16)}
                    </td>
                    <td className="px-3 py-1.5 font-medium text-slate-900">
                      <span className="inline-flex items-center gap-1.5">
                        <WeatherIcon category={slot.weather_category} className="h-3.5 w-3.5" />
                        {slot.weather_desc}
                      </span>
                    </td>
                    <td className="px-3 py-1.5 text-right tabular-nums text-slate-800">
                      {slot.temp_c !== null ? `${formatNumberId(slot.temp_c, 0)} °C` : "-"}
                    </td>
                    <td className="px-3 py-1.5 text-right tabular-nums text-slate-700">
                      {slot.humidity_pct !== null ? `${slot.humidity_pct}%` : "-"}
                    </td>
                    <td className="px-3 py-1.5 text-right tabular-nums text-slate-700">
                      {slot.wind_speed_kmh !== null
                        ? `${formatNumberId(slot.wind_speed_kmh, 1)} km/jam${slot.wind_dir ? ` (${slot.wind_dir})` : ""}`
                        : "-"}
                    </td>
                    <td className="px-3 py-1.5 text-right tabular-nums text-slate-700">
                      {slot.cloud_cover_pct !== null ? `${slot.cloud_cover_pct}%` : "-"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
