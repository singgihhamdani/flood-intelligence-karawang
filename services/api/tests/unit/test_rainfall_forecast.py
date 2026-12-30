"""Unit tests for official BMKG + Open-Meteo real-time weather forecast service."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
import pytest

from app.core.errors import AppError
from app.modules.rainfall.forecast_service import (
    classify_24h_rain,
    clear_forecast_cache,
    get_weather_forecast,
    get_weather_overview_summary,
    map_bmkg_desc_category,
    map_wmo_weather,
)

SAMPLE_BMKG_JSON: dict[str, Any] = {
    "lokasi": {
        "desa": "Karawang Kulon",
        "kecamatan": "Karawang Barat",
        "kotkab": "Karawang",
    },
    "data": [
        {
            "cuaca": [
                [
                    {
                        "local_datetime": "2026-12-27 00:00:00",
                        "weather_desc": "Hujan Ringan",
                        "t": 26,
                        "hu": 91,
                        "ws": 8.5,
                        "wd": "SW",
                        "tcc": 85,
                    },
                    {
                        "local_datetime": "2026-12-27 03:00:00",
                        "weather_desc": "Hujan Petir",
                        "t": 25,
                        "hu": 94,
                        "ws": 11.0,
                        "wd": "W",
                        "tcc": 95,
                    },
                ]
            ]
        }
    ],
}

SAMPLE_OPEN_METEO_JSON: dict[str, Any] = {
    "latitude": -6.305,
    "longitude": 107.301,
    "timezone": "Asia/Jakarta",
    "current": {
        "time": "2026-12-27T00:00",
        "temperature_2m": 26.4,
        "relative_humidity_2m": 90,
        "precipitation": 1.2,
        "weather_code": 61,
        "wind_speed_10m": 7.5,
    },
    "hourly": {
        "time": [f"2026-12-27T{h:02d}:00" for h in range(24)],
        "temperature_2m": [25.0 + (h % 6) * 0.5 for h in range(24)],
        "relative_humidity_2m": [88 for _ in range(24)],
        "precipitation": [1.5 if 12 <= h < 18 else 0.2 for h in range(24)],
        "precipitation_probability": [75 if 12 <= h < 18 else 20 for h in range(24)],
        "weather_code": [95 if h == 15 else 61 for h in range(24)],
        "wind_speed_10m": [8.0 for _ in range(24)],
    },
    "daily": {
        "time": ["2026-12-27", "2026-12-28"],
        "weather_code": [95, 61],
        "temperature_2m_max": [31.2, 30.5],
        "temperature_2m_min": [24.1, 23.9],
        "precipitation_sum": [12.6, 5.4],
        "precipitation_probability_max": [80, 60],
        "wind_speed_10m_max": [14.2, 11.0],
    },
}


def _mock_client(
    *,
    bmkg_ok: bool = True,
    om_ok: bool = True,
    call_counter: dict[str, int] | None = None,
) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        host = request.url.host
        if call_counter is not None:
            call_counter[host] = call_counter.get(host, 0) + 1
        if "bmkg.go.id" in host:
            if bmkg_ok:
                return httpx.Response(200, json=SAMPLE_BMKG_JSON)
            return httpx.Response(503, text="BMKG unavailable")
        if "open-meteo.com" in host:
            if om_ok:
                return httpx.Response(200, json=SAMPLE_OPEN_METEO_JSON)
            return httpx.Response(503, text="Open-Meteo unavailable")
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_weather_code_and_rain_helpers() -> None:
    assert map_wmo_weather(0) == ("Cerah", "clear")
    assert map_wmo_weather(95) == ("Hujan Petir", "thunderstorm")
    assert map_bmkg_desc_category("Hujan Petir") == "thunderstorm"
    assert map_bmkg_desc_category("Cerah Berawan") == "partly_cloudy"
    assert classify_24h_rain(0.0)[0] == "dry"
    assert classify_24h_rain(12.5)[0] == "light"
    assert classify_24h_rain(35.0)[0] == "moderate"
    assert classify_24h_rain(75.0)[0] == "heavy"
    assert classify_24h_rain(120.0)[0] == "very_heavy"


def test_get_weather_forecast_merges_bmkg_and_open_meteo_with_cache() -> None:
    clear_forecast_cache()
    fixed_now = datetime(2026, 12, 27, 0, 0, tzinfo=timezone(timedelta(hours=7)))
    counts: dict[str, int] = {}
    with _mock_client(bmkg_ok=True, om_ok=True, call_counter=counts) as client:
        fc1 = get_weather_forecast("karawang_barat", http_client=client, now_wib=fixed_now)
        fc2 = get_weather_forecast("karawang_barat", http_client=client, now_wib=fixed_now)

    assert fc1.bmkg_status == "ok"
    assert fc1.open_meteo_status == "ok"
    assert fc1.bmkg_location_label == "Karawang Kulon, Karawang Barat, Karawang"
    assert len(fc1.bmkg_slots) == 2
    assert len(fc1.hourly) == 24
    assert len(fc1.daily) == 2
    assert fc1.current is not None
    assert fc1.current.bmkg_weather_desc == "Hujan Ringan"
    assert fc1.current.rain_next_24h_mm == pytest.approx(12.6, abs=0.2)
    assert fc1.current.max_prob_next_24h_pct == 75
    # Second call served strictly from 15-min TTL cache (only 1 call per upstream)
    assert fc2.fetched_at_wib == fc1.fetched_at_wib
    assert counts["api.bmkg.go.id"] == 1
    assert counts["api.open-meteo.com"] == 1


def test_get_weather_forecast_graceful_fallback_when_bmkg_unavailable() -> None:
    clear_forecast_cache()
    with _mock_client(bmkg_ok=False, om_ok=True) as client:
        fc = get_weather_forecast("karangligar", http_client=client)
    assert fc.bmkg_status == "unavailable"
    assert fc.open_meteo_status == "ok"
    assert fc.current is not None
    assert fc.current.weather_label == "Hujan Ringan"
    assert len(fc.daily) == 2


def test_get_weather_forecast_raises_503_when_both_upstreams_fail() -> None:
    clear_forecast_cache()
    with _mock_client(bmkg_ok=False, om_ok=False) as client, pytest.raises(AppError) as exc_info:
        get_weather_forecast("karawang_barat", http_client=client)
    assert exc_info.value.status_code == 503


def test_get_weather_forecast_unknown_station_returns_404() -> None:
    with pytest.raises(AppError) as exc_info:
        get_weather_forecast("unknown_station")
    assert exc_info.value.status_code == 404


def test_get_weather_overview_summary_returns_two_stations() -> None:
    clear_forecast_cache()
    with _mock_client(bmkg_ok=True, om_ok=True) as client:
        summary = get_weather_overview_summary(http_client=client)
    assert len(summary.stations) == 2
    assert summary.stations[0].station_id == "karawang_barat"
    assert summary.stations[1].station_id == "hulu_bandung"
