"""Real-time 7-day weather & rainfall forecast service (Official BMKG + Open-Meteo).

Combines two free, keyless, legal upstream providers behind a 15-minute TTL cache:
  1. BMKG Public Forecast API (api.bmkg.go.id): official 3-hourly village forecast (3 days)
  2. Open-Meteo Forecast API (api.open-meteo.com, ECMWF/GFS): hourly mm/h, prob %, 7-day daily

Scientific honesty guardrails (PRD v1.1):
  - Never synthesizes fallback numbers when upstream APIs are unavailable.
  - Explicitly separates `bmkg_status` and `open_meteo_status` with WIB fetch timestamps.
  - Clearly labels output as meteorological forecast (not automated flood-stage prediction).
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from threading import Lock
from time import monotonic
from typing import Any

import httpx

from app.core.errors import AppError
from app.modules.rainfall.schemas import (
    BmkgSlotOut,
    WeatherCategory,
    WeatherCurrentOut,
    WeatherDailyPointOut,
    WeatherForecastOut,
    WeatherHourlyPointOut,
    WeatherOverviewStationOut,
    WeatherOverviewSummaryOut,
    WeatherStationOut,
)

WIB = timezone(timedelta(hours=7))
CACHE_TTL_SECONDS = 900.0  # 15 minutes
UPSTREAM_TIMEOUT_SECONDS = 6.0

_METEOROLOGICAL_NOTICE = (
    "Prakiraan cuaca & curah hujan meteorologis berbasis API Publik Resmi BMKG (3-jaman) "
    "dan model global Open-Meteo (ECMWF/GFS, 7 hari). Bukan prediksi tinggi muka air atau "
    "banjir otomatis karena aliran Citarum tetap dipengaruhi operasi Waduk Jatiluhur serta "
    "Bendung Curug dan Walahar."
)


@dataclass(frozen=True)
class WeatherStationSpec:
    id: str
    name: str
    short_name: str
    role: str
    role_label: str
    lat: float
    lon: float
    bmkg_adm4: str
    bmkg_location_hint: str


WEATHER_STATIONS: tuple[WeatherStationSpec, ...] = (
    WeatherStationSpec(
        id="karawang_barat",
        name="Karawang Kota (Karawang Barat)",
        short_name="Karawang Kota",
        role="downstream",
        role_label="Hilir Citarum & Pusat Kota",
        lat=-6.305,
        lon=107.301,
        bmkg_adm4="32.15.01.1001",
        bmkg_location_hint="Karawang Kulon, Karawang Barat",
    ),
    WeatherStationSpec(
        id="karangligar",
        name="Telukjambe Barat (Karangligar)",
        short_name="Karangligar",
        role="downstream",
        role_label="Pertemuan Citarum–Cibeet",
        lat=-6.3205,
        lon=107.2527,
        bmkg_adm4="32.15.27.2003",
        bmkg_location_hint="Karangligar, Telukjambe Barat",
    ),
    WeatherStationSpec(
        id="pesisir_cibuaya",
        name="Pesisir Utara (Sedari, Cibuaya)",
        short_name="Pesisir Cibuaya",
        role="coastal",
        role_label="Zona Pesisir & Rob",
        lat=-5.9833,
        lon=107.3011,
        bmkg_adm4="32.15.11.2007",
        bmkg_location_hint="Sedari, Cibuaya",
    ),
    WeatherStationSpec(
        id="waduk_jatiluhur",
        name="Zona Waduk Jatiluhur (Purwakarta)",
        short_name="Waduk Jatiluhur",
        role="reservoir_zone",
        role_label="Hulu Langsung Karawang",
        lat=-6.525,
        lon=107.386,
        bmkg_adm4="32.14.05.2001",
        bmkg_location_hint="Sukatani, Purwakarta",
    ),
    WeatherStationSpec(
        id="hulu_bandung",
        name="Hulu DAS Citarum (Kertasari, Bandung)",
        short_name="Hulu Bandung",
        role="upstream",
        role_label="Hulu DAS Citarum",
        lat=-7.202,
        lon=107.665,
        bmkg_adm4="32.04.31.2001",
        bmkg_location_hint="Sukapura, Kertasari, Bandung",
    ),
)

STATIONS_BY_ID: dict[str, WeatherStationSpec] = {s.id: s for s in WEATHER_STATIONS}

_FORECAST_CACHE: dict[str, tuple[float, WeatherForecastOut]] = {}
_CACHE_LOCK = Lock()


def clear_forecast_cache() -> None:
    """Clear in-memory forecast cache (used in unit tests)."""
    with _CACHE_LOCK:
        _FORECAST_CACHE.clear()


def map_wmo_weather(code: int | None) -> tuple[str, WeatherCategory]:
    """Map WMO weather interpretation code (0-99) to Indonesian label and icon category."""
    if code is None:
        return ("Tidak diketahui", "cloudy")
    if code == 0:
        return ("Cerah", "clear")
    if code in {1, 2}:
        return ("Cerah Berawan", "partly_cloudy")
    if code == 3:
        return ("Berawan", "cloudy")
    if code in {45, 48}:
        return ("Berkabut", "fog")
    if code in {51, 53, 55, 56, 57}:
        return ("Gerimis", "drizzle")
    if code in {61, 80}:
        return ("Hujan Ringan", "rain")
    if code in {63, 81}:
        return ("Hujan Sedang", "rain")
    if code in {65, 66, 67, 82}:
        return ("Hujan Lebat", "heavy_rain")
    if code in {95, 96, 99}:
        return ("Hujan Petir", "thunderstorm")
    return ("Berawan", "cloudy")


def map_bmkg_desc_category(desc: str | None) -> WeatherCategory:
    """Map Indonesian BMKG weather description string to a clean visual icon category."""
    text = (desc or "").strip().lower()
    if "petir" in text or "kilat" in text:
        return "thunderstorm"
    if "lebat" in text or "ekstrem" in text:
        return "heavy_rain"
    if "hujan" in text:
        return "rain"
    if "gerimis" in text:
        return "drizzle"
    if "kabut" in text or "asap" in text or "udara kabur" in text:
        return "fog"
    if "cerah berawan" in text:
        return "partly_cloudy"
    if "cerah" in text:
        return "clear"
    return "cloudy"


def classify_24h_rain(mm_24h: float | None) -> tuple[str, str]:
    """Classify 24-hour accumulated rainfall (BMKG daily threshold conventions)."""
    if mm_24h is None or mm_24h < 0.5:
        return ("dry", "Nihil / Kering")
    if mm_24h < 20.0:
        return ("light", "Hujan Ringan")
    if mm_24h < 50.0:
        return ("moderate", "Hujan Sedang")
    if mm_24h < 100.0:
        return ("heavy", "Hujan Lebat")
    return ("very_heavy", "Hujan Sangat Lebat")


def _safe_float(val: Any) -> float | None:
    if val is None:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _safe_int(val: Any) -> int | None:
    if val is None:
        return None
    try:
        return int(round(float(val)))
    except (TypeError, ValueError):
        return None


def _fetch_bmkg_raw(station: WeatherStationSpec, client: httpx.Client) -> dict[str, Any] | None:
    url = f"https://api.bmkg.go.id/publik/prakiraan-cuaca?adm4={station.bmkg_adm4}"
    try:
        resp = client.get(url)
        if resp.status_code != 200:
            return None
        payload = resp.json()
        if isinstance(payload, dict) and payload.get("data"):
            return payload
    except Exception:
        return None
    return None


def _fetch_open_meteo_raw(
    station: WeatherStationSpec, client: httpx.Client
) -> dict[str, Any] | None:
    params = {
        "latitude": f"{station.lat:.4f}",
        "longitude": f"{station.lon:.4f}",
        "current": (
            "temperature_2m,relative_humidity_2m,precipitation,weather_code,wind_speed_10m"
        ),
        "hourly": (
            "temperature_2m,relative_humidity_2m,precipitation,"
            "precipitation_probability,weather_code,wind_speed_10m"
        ),
        "daily": (
            "weather_code,temperature_2m_max,temperature_2m_min,"
            "precipitation_sum,precipitation_probability_max,wind_speed_10m_max"
        ),
        "timezone": "Asia/Jakarta",
        "forecast_days": "7",
    }
    try:
        resp = client.get("https://api.open-meteo.com/v1/forecast", params=params)
        if resp.status_code != 200:
            return None
        payload = resp.json()
        if isinstance(payload, dict) and ("hourly" in payload or "daily" in payload):
            return payload
    except Exception:
        return None
    return None


def _parse_bmkg_slots(raw: dict[str, Any]) -> tuple[str | None, list[BmkgSlotOut]]:
    lokasi = raw.get("lokasi") or {}
    parts = [
        str(lokasi.get(k)).strip()
        for k in ("desa", "kecamatan", "kotkab")
        if lokasi.get(k)
    ]
    loc_label = ", ".join(parts) if parts else None

    data_list = raw.get("data") or []
    if not data_list or not isinstance(data_list[0], dict):
        return (loc_label, [])

    cuaca_days = data_list[0].get("cuaca") or []
    slots: list[BmkgSlotOut] = []
    for day_group in cuaca_days:
        if not isinstance(day_group, list):
            continue
        for item in day_group:
            if not isinstance(item, dict):
                continue
            local_dt = str(item.get("local_datetime") or "").strip()
            if not local_dt:
                continue
            desc = str(item.get("weather_desc") or "Berawan").strip()
            slots.append(
                BmkgSlotOut(
                    local_datetime=local_dt,
                    weather_desc=desc,
                    weather_category=map_bmkg_desc_category(desc),
                    temp_c=_safe_float(item.get("t")),
                    humidity_pct=_safe_int(item.get("hu")),
                    wind_speed_kmh=_safe_float(item.get("ws")),
                    wind_dir=str(item.get("wd") or "").strip() or None,
                    cloud_cover_pct=_safe_int(item.get("tcc")),
                )
            )
    return (loc_label, slots)


def _parse_open_meteo(
    raw: dict[str, Any],
    now_wib: datetime,
) -> tuple[
    WeatherCurrentOut | None,
    list[WeatherHourlyPointOut],
    list[WeatherDailyPointOut],
    float | None,
    int | None,
]:
    hourly_block = raw.get("hourly") or {}
    h_times = hourly_block.get("time") or []
    h_temp = hourly_block.get("temperature_2m") or []
    h_hum = hourly_block.get("relative_humidity_2m") or []
    h_precip = hourly_block.get("precipitation") or []
    h_prob = hourly_block.get("precipitation_probability") or []
    h_code = hourly_block.get("weather_code") or []
    h_wind = hourly_block.get("wind_speed_10m") or []

    hourly: list[WeatherHourlyPointOut] = []
    for i, ts in enumerate(h_times):
        code = _safe_int(h_code[i]) if i < len(h_code) else None
        label, cat = map_wmo_weather(code)
        hourly.append(
            WeatherHourlyPointOut(
                time=str(ts),
                temp_c=_safe_float(h_temp[i]) if i < len(h_temp) else None,
                humidity_pct=_safe_int(h_hum[i]) if i < len(h_hum) else None,
                precipitation_mm=_safe_float(h_precip[i]) if i < len(h_precip) else None,
                precipitation_prob_pct=_safe_int(h_prob[i]) if i < len(h_prob) else None,
                wind_speed_kmh=_safe_float(h_wind[i]) if i < len(h_wind) else None,
                weather_code=code,
                weather_label=label,
                weather_category=cat,
            )
        )

    # Compute exact next-24-hour rainfall total & peak probability from current WIB hour
    now_hour_str = now_wib.strftime("%Y-%m-%dT%H:00")
    start_idx = 0
    for idx, pt in enumerate(hourly):
        if pt.time >= now_hour_str:
            start_idx = idx
            break
    next_24 = hourly[start_idx : start_idx + 24]
    rain_24h: float | None = None
    max_prob_24h: int | None = None
    if next_24:
        rain_vals = [p.precipitation_mm for p in next_24 if p.precipitation_mm is not None]
        if rain_vals:
            rain_24h = round(sum(rain_vals), 1)
        prob_vals = [
            p.precipitation_prob_pct for p in next_24 if p.precipitation_prob_pct is not None
        ]
        if prob_vals:
            max_prob_24h = max(prob_vals)

    daily_block = raw.get("daily") or {}
    d_times = daily_block.get("time") or []
    d_code = daily_block.get("weather_code") or []
    d_tmax = daily_block.get("temperature_2m_max") or []
    d_tmin = daily_block.get("temperature_2m_min") or []
    d_psum = daily_block.get("precipitation_sum") or []
    d_pprob = daily_block.get("precipitation_probability_max") or []
    d_wmax = daily_block.get("wind_speed_10m_max") or []

    daily: list[WeatherDailyPointOut] = []
    for i, day_str in enumerate(d_times):
        code = _safe_int(d_code[i]) if i < len(d_code) else None
        label, cat = map_wmo_weather(code)
        daily.append(
            WeatherDailyPointOut(
                date=str(day_str),
                temp_max_c=_safe_float(d_tmax[i]) if i < len(d_tmax) else None,
                temp_min_c=_safe_float(d_tmin[i]) if i < len(d_tmin) else None,
                precipitation_sum_mm=_safe_float(d_psum[i]) if i < len(d_psum) else None,
                precipitation_prob_max_pct=_safe_int(d_pprob[i]) if i < len(d_pprob) else None,
                wind_speed_max_kmh=_safe_float(d_wmax[i]) if i < len(d_wmax) else None,
                weather_code=code,
                weather_label=label,
                weather_category=cat,
            )
        )

    cur_block = raw.get("current") or {}
    current: WeatherCurrentOut | None = None
    if cur_block:
        code = _safe_int(cur_block.get("weather_code"))
        label, cat = map_wmo_weather(code)
        cur_prob = next_24[0].precipitation_prob_pct if next_24 else None
        current = WeatherCurrentOut(
            observed_at=str(cur_block.get("time") or now_hour_str),
            temp_c=_safe_float(cur_block.get("temperature_2m")),
            humidity_pct=_safe_int(cur_block.get("relative_humidity_2m")),
            precipitation_mm=_safe_float(cur_block.get("precipitation")),
            precipitation_prob_pct=cur_prob,
            wind_speed_kmh=_safe_float(cur_block.get("wind_speed_10m")),
            weather_label=label,
            weather_category=cat,
            bmkg_weather_desc=None,
            rain_next_24h_mm=rain_24h,
            max_prob_next_24h_pct=max_prob_24h,
        )

    return (current, hourly, daily, rain_24h, max_prob_24h)


def _station_to_out(spec: WeatherStationSpec) -> WeatherStationOut:
    return WeatherStationOut(
        id=spec.id,
        name=spec.name,
        short_name=spec.short_name,
        role=spec.role,
        role_label=spec.role_label,
        lat=spec.lat,
        lon=spec.lon,
        bmkg_adm4=spec.bmkg_adm4,
    )


def get_weather_forecast(
    station_id: str = "karawang_barat",
    *,
    http_client: httpx.Client | None = None,
    bypass_cache: bool = False,
    now_wib: datetime | None = None,
) -> WeatherForecastOut:
    """Fetch (or serve cached) merged BMKG + Open-Meteo 7-day forecast for a station."""
    spec = STATIONS_BY_ID.get(station_id)
    if spec is None:
        raise AppError(
            status_code=404,
            title="Not Found",
            detail=f"Titik pantau cuaca '{station_id}' tidak terdaftar.",
            error_code="weather-station-not-found",
        )

    now_mono = monotonic()
    if not bypass_cache:
        with _CACHE_LOCK:
            cached = _FORECAST_CACHE.get(station_id)
            if cached is not None and cached[0] > now_mono:
                return cached[1]

    owns_client = http_client is None
    client = http_client or httpx.Client(
        timeout=UPSTREAM_TIMEOUT_SECONDS,
        follow_redirects=True,
        headers={"User-Agent": "FloodIntelligenceKarawang/1.0"},
    )
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            f_bmkg = pool.submit(_fetch_bmkg_raw, spec, client)
            f_om = pool.submit(_fetch_open_meteo_raw, spec, client)
            bmkg_raw = f_bmkg.result()
            om_raw = f_om.result()
    finally:
        if owns_client:
            client.close()

    if bmkg_raw is None and om_raw is None:
        raise AppError(
            status_code=503,
            title="Service Unavailable",
            detail=(
                "Layanan prakiraan cuaca BMKG dan Open-Meteo sedang tidak dapat dihubungi. "
                "Silakan coba muat ulang beberapa saat lagi."
            ),
            error_code="weather-upstream-unavailable",
        )

    effective_now_wib = now_wib if now_wib is not None else datetime.now(tz=WIB)
    bmkg_loc: str | None = None
    bmkg_slots: list[BmkgSlotOut] = []
    if bmkg_raw is not None:
        bmkg_loc, bmkg_slots = _parse_bmkg_slots(bmkg_raw)

    current: WeatherCurrentOut | None = None
    hourly: list[WeatherHourlyPointOut] = []
    daily: list[WeatherDailyPointOut] = []
    if om_raw is not None:
        current, hourly, daily, _, _ = _parse_open_meteo(om_raw, effective_now_wib)

    # Merge official BMKG current slot description onto `current` (or build from BMKG if OM down)
    nearest_bmkg = bmkg_slots[0] if bmkg_slots else None
    if current is not None and nearest_bmkg is not None:
        current = current.model_copy(
            update={
                "bmkg_weather_desc": nearest_bmkg.weather_desc,
                "weather_label": nearest_bmkg.weather_desc,
                "weather_category": nearest_bmkg.weather_category,
            }
        )
    elif current is None and nearest_bmkg is not None:
        current = WeatherCurrentOut(
            observed_at=nearest_bmkg.local_datetime,
            temp_c=nearest_bmkg.temp_c,
            humidity_pct=nearest_bmkg.humidity_pct,
            precipitation_mm=None,
            precipitation_prob_pct=None,
            wind_speed_kmh=nearest_bmkg.wind_speed_kmh,
            weather_label=nearest_bmkg.weather_desc,
            weather_category=nearest_bmkg.weather_category,
            bmkg_weather_desc=nearest_bmkg.weather_desc,
            rain_next_24h_mm=None,
            max_prob_next_24h_pct=None,
        )

    result = WeatherForecastOut(
        station=_station_to_out(spec),
        stations=[_station_to_out(s) for s in WEATHER_STATIONS],
        fetched_at_wib=effective_now_wib.isoformat(),
        timezone="Asia/Jakarta",
        bmkg_status="ok" if bmkg_raw is not None and bmkg_slots else "unavailable",
        bmkg_location_label=bmkg_loc or spec.bmkg_location_hint,
        open_meteo_status="ok" if om_raw is not None and hourly else "unavailable",
        source_attribution=(
            "BMKG (Badan Meteorologi, Klimatologi, dan Geofisika) & Open-Meteo (ECMWF/GFS)"
        ),
        meteorological_notice=_METEOROLOGICAL_NOTICE,
        current=current,
        hourly=hourly,
        daily=daily,
        bmkg_slots=bmkg_slots,
    )

    with _CACHE_LOCK:
        _FORECAST_CACHE[station_id] = (monotonic() + CACHE_TTL_SECONDS, result)
    return result


def get_weather_overview_summary(
    *,
    http_client: httpx.Client | None = None,
    bypass_cache: bool = False,
) -> WeatherOverviewSummaryOut:
    """Return compact downstream (Karawang) vs upstream (Bandung) 24h weather summary."""
    target_ids = ("karawang_barat", "hulu_bandung")
    items: list[WeatherOverviewStationOut] = []

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(
                get_weather_forecast,
                sid,
                http_client=http_client,
                bypass_cache=bypass_cache,
            )
            for sid in target_ids
        ]
        forecasts: list[WeatherForecastOut] = []
        for fut in futures:
            try:
                forecasts.append(fut.result())
            except AppError:
                continue

    if not forecasts:
        raise AppError(
            status_code=503,
            title="Service Unavailable",
            detail="Ringkasan prakiraan cuaca BMKG & Open-Meteo sedang tidak tersedia.",
            error_code="weather-upstream-unavailable",
        )

    for fc in forecasts:
        cur = fc.current
        rain_24h = cur.rain_next_24h_mm if cur else None
        cls_code, cls_label = classify_24h_rain(rain_24h)
        items.append(
            WeatherOverviewStationOut(
                station_id=fc.station.id,
                station_name=fc.station.short_name,
                role_label=fc.station.role_label,
                bmkg_location_label=fc.bmkg_location_label,
                temp_c=cur.temp_c if cur else None,
                humidity_pct=cur.humidity_pct if cur else None,
                wind_speed_kmh=cur.wind_speed_kmh if cur else None,
                weather_label=cur.weather_label if cur else "Tidak tersedia",
                weather_category=cur.weather_category if cur else "cloudy",
                rain_next_24h_mm=rain_24h,
                max_prob_next_24h_pct=cur.max_prob_next_24h_pct if cur else None,
                rain_24h_class=cls_code,
                rain_24h_label=cls_label,
                bmkg_status=fc.bmkg_status,
                open_meteo_status=fc.open_meteo_status,
            )
        )

    return WeatherOverviewSummaryOut(
        fetched_at_wib=forecasts[0].fetched_at_wib,
        source_attribution=forecasts[0].source_attribution,
        meteorological_notice=_METEOROLOGICAL_NOTICE,
        stations=items,
    )
