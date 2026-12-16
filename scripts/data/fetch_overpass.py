"""Download PD-09 (OSM rivers) and PD-10 (OSM critical facilities) via Overpass API.

Uses 2x2 spatial tiling and `out geom` to keep Overpass requests small, fast, and
resilient against public Overpass rate limits/timeouts.

Usage:
    uv run --project services/api python scripts/data/fetch_overpass.py

Outputs:
    - data/inbox/pd09_osm_rivers/karawang_osm_rivers.gpkg + manifest.json
    - data/inbox/pd10_osm_facilities/karawang_osm_facilities.gpkg + manifest.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import geopandas as gpd
import httpx
from shapely.geometry import LineString, Point

OVERPASS_ENDPOINTS: tuple[str, ...] = (
    "https://overpass-api.de/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
    "https://z.overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
)
METRIC_EPSG = 32748
USER_AGENT = "FloodIntelligencePlatform-Karawang/0.1 (non-commercial prototype)"
OSM_LICENSE = "Open Database License (ODbL) 1.0"
OSM_LICENSE_URL = "https://opendatacommons.org/licenses/odbl/1-0/"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_bbox(
    aoi_path: Path,
    region_config_path: Path,
    buffer_km: float,
) -> tuple[float, float, float, float, str]:
    """Return (min_lon, min_lat, max_lon, max_lat, source_note) in WGS 84."""
    if aoi_path.is_file():
        gdf = gpd.read_file(aoi_path)
        if gdf.crs is None:
            raise ValueError(f"AOI file {aoi_path} has no CRS.")
        buffered = gdf.to_crs(epsg=METRIC_EPSG).buffer(buffer_km * 1000.0).to_crs(epsg=4326)
        minx, miny, maxx, maxy = buffered.total_bounds
        return (
            round(float(minx), 5),
            round(float(miny), 5),
            round(float(maxx), 5),
            round(float(maxy), 5),
            f"{aoi_path.as_posix()} (+{buffer_km} km buffer in EPSG:{METRIC_EPSG})",
        )

    raw_cfg = json.loads(region_config_path.read_text(encoding="utf-8"))
    bbox = raw_cfg["default_view"]["bbox"]
    return (
        float(bbox[0]),
        float(bbox[1]),
        float(bbox[2]),
        float(bbox[3]),
        f"{region_config_path.as_posix()} (approximate default_view bbox)",
    )


def split_bbox_grid(
    bbox: tuple[float, float, float, float],
    nx: int = 2,
    ny: int = 2,
) -> list[tuple[float, float, float, float]]:
    min_lon, min_lat, max_lon, max_lat = bbox
    dx = (max_lon - min_lon) / nx
    dy = (max_lat - min_lat) / ny
    tiles: list[tuple[float, float, float, float]] = []
    for ix in range(nx):
        for iy in range(ny):
            tiles.append(
                (
                    round(min_lon + ix * dx, 5),
                    round(min_lat + iy * dy, 5),
                    round(min_lon + (ix + 1) * dx, 5),
                    round(min_lat + (iy + 1) * dy, 5),
                )
            )
    return tiles


def query_overpass(ql: str) -> tuple[dict[str, Any], str]:
    """Execute an Overpass QL query with multi-mirror fallback and exponential backoff."""
    last_error: Exception | None = None
    for round_idx in range(1, 4):
        for endpoint in OVERPASS_ENDPOINTS:
            try:
                print(
                    f"  Querying Overpass ({endpoint}, round {round_idx})...",
                    flush=True,
                )
                with httpx.Client(
                    follow_redirects=True,
                    timeout=httpx.Timeout(connect=20.0, read=120.0, write=30.0, pool=30.0),
                    headers={"User-Agent": USER_AGENT},
                ) as client:
                    resp = client.post(endpoint, data={"data": ql})
                    resp.raise_for_status()
                    data = resp.json()
                    if "elements" not in data:
                        raise ValueError("Unexpected Overpass payload without 'elements'")
                    return data, endpoint
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                last_error = exc
                print(f"  Overpass warning ({endpoint}): {exc}", flush=True)
                time.sleep(3 * round_idx)
        backoff = 8 * round_idx
        print(f"  All mirrors busy on round {round_idx}; waiting {backoff}s...", flush=True)
        time.sleep(backoff)
    raise RuntimeError(f"All Overpass endpoints failed: {last_error}")


def classify_facility(tags: dict[str, Any]) -> str | None:
    """Map OSM tags to DATABASE_DESIGN.md critical_facilities.facility_type enum."""
    amenity = str(tags.get("amenity", "")).lower()
    healthcare = str(tags.get("healthcare", "")).lower()
    office = str(tags.get("office", "")).lower()
    emergency = str(tags.get("emergency", "")).lower()
    social = str(tags.get("social_facility", "")).lower()
    name = str(tags.get("name", "")).lower()

    if "puskesmas" in name:
        return "puskesmas"
    if amenity == "hospital" or healthcare == "hospital":
        return "hospital"
    if amenity in ("clinic", "doctors") or healthcare in ("clinic", "centre", "doctor"):
        return "clinic"
    if amenity in ("school", "college", "university", "kindergarten"):
        return "school"
    if amenity == "fire_station":
        return "fire_station"
    if amenity == "police":
        return "police"
    if amenity == "townhall" or office == "government":
        return "government_office"
    if emergency == "assembly_point" or social == "shelter":
        return "evacuation_site"
    return None


def fetch_rivers(bbox: tuple[float, float, float, float], bbox_note: str, out_dir: Path) -> None:
    """Fetch PD-09 OSM waterways (river, canal, stream, drain) via 2x2 tiled `out geom` queries."""
    print("[PD-09] Fetching OSM waterways (2x2 tiles, out geom)...", flush=True)
    downloaded_at = datetime.now(UTC).isoformat()

    tiles = split_bbox_grid(bbox, nx=2, ny=2)
    seen_ways: set[int] = set()
    rows: list[dict[str, Any]] = []
    geoms: list[LineString] = []
    skipped_short = 0
    endpoints_used: set[str] = set()

    template_ql = (
        '[out:json][timeout:90];\n'
        'way["waterway"~"^(river|canal|stream|drain)$"]({south},{west},{north},{east});\n'
        'out geom;\n'
    )

    for idx, (west, south, east, north) in enumerate(tiles, start=1):
        print(f"  [PD-09] Tile {idx}/{len(tiles)} ({west},{south},{east},{north})", flush=True)
        ql = template_ql.format(south=south, west=west, north=north, east=east)
        payload, endpoint = query_overpass(ql)
        endpoints_used.add(endpoint)

        for elem in payload.get("elements", []):
            if elem.get("type") != "way":
                continue
            way_id = int(elem["id"])
            if way_id in seen_ways:
                continue
            geom_pts = elem.get("geometry") or []
            coords = [(float(pt["lon"]), float(pt["lat"])) for pt in geom_pts if "lon" in pt and "lat" in pt]
            if len(coords) < 2:
                skipped_short += 1
                continue
            seen_ways.add(way_id)
            tags = elem.get("tags") or {}
            rows.append(
                {
                    "source_feature_id": f"way/{way_id}",
                    "name": tags.get("name"),
                    "river_class": str(tags.get("waterway", "unknown")),
                    "intermittent": tags.get("intermittent"),
                    "width": tags.get("width"),
                    "prototype_source": True,
                }
            )
            geoms.append(LineString(coords))
        time.sleep(4.0)

    if not rows:
        raise RuntimeError("No waterway features returned from Overpass.")

    gdf = gpd.GeoDataFrame(rows, geometry=geoms, crs="EPSG:4326")
    gdf["length_m"] = gdf.to_crs(epsg=METRIC_EPSG).geometry.length.round(2)

    out_dir.mkdir(parents=True, exist_ok=True)
    gpkg_path = out_dir / "karawang_osm_rivers.gpkg"
    if gpkg_path.exists():
        gpkg_path.unlink()
    gdf.to_file(gpkg_path, layer="rivers", driver="GPKG")

    class_counts = {str(k): int(v) for k, v in gdf["river_class"].value_counts().items()}
    manifest = {
        "schema_version": "1.0",
        "dataset_id": "PD-09",
        "dataset_slug": "karawang-rivers-osm",
        "region_code": "karawang",
        "prototype_source": True,
        "visibility": "internal",
        "data_origin": "reported",
        "source": {
            "provider": "OpenStreetMap contributors (via Overpass API)",
            "download_urls": sorted(endpoints_used),
            "query_template": template_ql.strip(),
            "bbox_wgs84": list(bbox),
            "bbox_source": bbox_note,
            "tile_grid": "2x2",
            "license": OSM_LICENSE,
            "license_url": OSM_LICENSE_URL,
        },
        "downloaded_at": downloaded_at,
        "qa_summary": {
            "feature_count": len(gdf),
            "skipped_short_ways": skipped_short,
            "counts_by_river_class": class_counts,
            "total_length_km": round(float(gdf["length_m"].sum() / 1000.0), 2),
            "stored_crs_epsg": 4326,
            "metric_epsg": METRIC_EPSG,
        },
        "artifacts": [
            {
                "filename": gpkg_path.name,
                "asset_type": "geopackage",
                "crs_epsg": 4326,
                "sha256": sha256_file(gpkg_path),
                "size_bytes": gpkg_path.stat().st_size,
                "notes": "Layer: rivers (waterway=river|canal|stream|drain)",
            }
        ],
        "limitations": (
            "Data jaringan sungai dan saluran berasal dari OpenStreetMap (non-resmi, prototype). "
            "Kelengkapan nama, lebar saluran, dan konektivitas irigasi Karawang bervariasi; "
            "wajib diganti saat data BIG RBI / BBWS Citarum tersedia (ADR-035)."
        ),
    }

    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(
        f"[PD-09] Done: {len(gdf)} waterways ({class_counts}), "
        f"total {manifest['qa_summary']['total_length_km']} km -> {out_dir}",
        flush=True,
    )


def fetch_facilities(bbox: tuple[float, float, float, float], bbox_note: str, out_dir: Path) -> None:
    """Fetch PD-10 OSM critical facilities as Point geometries (centroids for ways/relations)."""
    min_lon, min_lat, max_lon, max_lat = bbox
    bbox_str = f"{min_lat},{min_lon},{max_lat},{max_lon}"
    ql = (
        f"[out:json][timeout:90];\n"
        f"(\n"
        f'  nwr["amenity"~"^(hospital|clinic|doctors|school|college|university|kindergarten|fire_station|police|townhall)$"]({bbox_str});\n'
        f'  nwr["healthcare"~"^(hospital|clinic|centre|doctor)$"]({bbox_str});\n'
        f'  nwr["office"="government"]({bbox_str});\n'
        f'  nwr["emergency"="assembly_point"]({bbox_str});\n'
        f'  nwr["social_facility"="shelter"]({bbox_str});\n'
        f");\n"
        f"out center tags;\n"
    )

    print("[PD-10] Fetching OSM critical facilities...", flush=True)
    downloaded_at = datetime.now(UTC).isoformat()
    payload, endpoint_used = query_overpass(ql)

    seen_ids: set[str] = set()
    rows: list[dict[str, Any]] = []
    geoms: list[Point] = []

    for elem in payload.get("elements", []):
        osm_id = f"{elem.get('type')}/{elem.get('id')}"
        if osm_id in seen_ids:
            continue
        tags = elem.get("tags") or {}
        facility_type = classify_facility(tags)
        if facility_type is None:
            continue

        lon = elem.get("lon")
        lat = elem.get("lat")
        if lon is None or lat is None:
            center = elem.get("center") or {}
            lon = center.get("lon")
            lat = center.get("lat")
        if lon is None or lat is None:
            continue

        seen_ids.add(osm_id)
        rows.append(
            {
                "source_feature_id": osm_id,
                "name": tags.get("name"),
                "facility_type": facility_type,
                "osm_amenity": tags.get("amenity"),
                "osm_healthcare": tags.get("healthcare"),
                "osm_office": tags.get("office"),
                "verification_status": "unverified",
                "prototype_source": True,
            }
        )
        geoms.append(Point(float(lon), float(lat)))

    if not rows:
        raise RuntimeError("No critical facilities returned from Overpass.")

    gdf = gpd.GeoDataFrame(rows, geometry=geoms, crs="EPSG:4326")

    out_dir.mkdir(parents=True, exist_ok=True)
    gpkg_path = out_dir / "karawang_osm_facilities.gpkg"
    if gpkg_path.exists():
        gpkg_path.unlink()
    gdf.to_file(gpkg_path, layer="critical_facilities", driver="GPKG")

    type_counts = {str(k): int(v) for k, v in gdf["facility_type"].value_counts().items()}
    manifest = {
        "schema_version": "1.0",
        "dataset_id": "PD-10",
        "dataset_slug": "karawang-critical-facilities-osm",
        "region_code": "karawang",
        "prototype_source": True,
        "visibility": "internal",
        "data_origin": "reported",
        "source": {
            "provider": "OpenStreetMap contributors (via Overpass API)",
            "download_url": endpoint_used,
            "query": ql.strip(),
            "bbox_wgs84": list(bbox),
            "bbox_source": bbox_note,
            "license": OSM_LICENSE,
            "license_url": OSM_LICENSE_URL,
        },
        "downloaded_at": downloaded_at,
        "qa_summary": {
            "feature_count": len(gdf),
            "counts_by_facility_type": type_counts,
            "named_feature_count": int(gdf["name"].notna().sum()),
            "stored_crs_epsg": 4326,
        },
        "artifacts": [
            {
                "filename": gpkg_path.name,
                "asset_type": "geopackage",
                "crs_epsg": 4326,
                "sha256": sha256_file(gpkg_path),
                "size_bytes": gpkg_path.stat().st_size,
                "notes": "Layer: critical_facilities (Point EPSG:4326; polygon centroids via Overpass out center)",
            }
        ],
        "limitations": (
            "Data fasilitas penting berasal dari OpenStreetMap (non-resmi, prototype). "
            "Kelengkapan fasilitas (sekolah, puskesmas, rumah sakit, kantor pemerintahan, titik evakuasi) "
            "bervariasi antar-desa dan berstatus unverified hingga diverifikasi data instansi."
        ),
    }

    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"[PD-10] Done: {len(gdf)} facilities ({type_counts}) -> {out_dir}", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Fetch PD-09 (OSM rivers) and PD-10 (OSM critical facilities) for Karawang."
    )
    parser.add_argument(
        "--aoi",
        type=Path,
        default=Path("data/inbox/pd01_hdx_boundaries/karawang_admin_aoi.geojson"),
        help="Path to PD-01 Karawang AOI GeoJSON (falls back to config/regions/karawang.json).",
    )
    parser.add_argument(
        "--region-config",
        type=Path,
        default=Path("config/regions/karawang.json"),
        help="Fallback region config JSON if AOI file does not exist.",
    )
    parser.add_argument(
        "--buffer-km",
        type=float,
        default=3.0,
        help="Buffer distance in km applied to AOI for Overpass bbox query (default: 3.0).",
    )
    parser.add_argument(
        "--rivers-dir",
        type=Path,
        default=Path("data/inbox/pd09_osm_rivers"),
    )
    parser.add_argument(
        "--facilities-dir",
        type=Path,
        default=Path("data/inbox/pd10_osm_facilities"),
    )
    args = parser.parse_args()

    bbox_min_lon, bbox_min_lat, bbox_max_lon, bbox_max_lat, bbox_note = resolve_bbox(
        args.aoi, args.region_config, args.buffer_km
    )
    bbox = (bbox_min_lon, bbox_min_lat, bbox_max_lon, bbox_max_lat)
    print(f"[OSM] Using bbox {bbox} from {bbox_note}", flush=True)

    fetch_rivers(bbox, bbox_note, args.rivers_dir)
    time.sleep(2)
    fetch_facilities(bbox, bbox_note, args.facilities_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
