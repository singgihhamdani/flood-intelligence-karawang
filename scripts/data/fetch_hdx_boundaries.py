"""Download and extract PD-01 (Karawang admin boundaries ADM2-ADM4) from HDX COD-AB.

Usage:
    uv run --project services/api python scripts/data/fetch_hdx_boundaries.py

Outputs (written to data/inbox/pd01_hdx_boundaries/):
    - karawang_admin_boundaries.gpkg  (layers: adm2_regency, adm3_districts, adm4_villages)
    - karawang_admin_aoi.geojson      (dissolved regency boundary for Colab N0)
    - karawang_districts.geojson      (ADM3 kecamatan polygons for Colab N3 rainfall)
    - manifest.json                   (source URL, license, download timestamp, SHA-256, QA)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import geopandas as gpd
import httpx
import pyogrio
from shapely import make_valid
from shapely.geometry import MultiPolygon, Polygon

HDX_DATASET_ID = "cod-ab-idn"
HDX_CKAN_URL = f"https://data.humdata.org/api/3/action/package_show?id={HDX_DATASET_ID}"
HDX_PAGE_URL = f"https://data.humdata.org/dataset/{HDX_DATASET_ID}"
TARGET_REGENCY = "karawang"
TARGET_PROVINCE_TOKENS = ("jawa barat", "west java")
METRIC_EPSG = 32748
USER_AGENT = "FloodIntelligencePlatform-Karawang/0.1 (non-commercial prototype)"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def pick_hdx_resource(resources: list[dict[str, Any]]) -> dict[str, Any]:
    """Prefer Geodatabase (.gdb.zip) for smaller download size, then Shapefile (.shp.zip)."""
    for suffix in (".gdb.zip", ".gpkg.zip", ".gpkg", ".shp.zip", ".geojson.zip"):
        for res in resources:
            name = str(res.get("name", "")).lower()
            url = str(res.get("url", "")).lower()
            if name.endswith(suffix) or url.endswith(suffix):
                return res
    raise RuntimeError("No supported GIS vector resource found in HDX dataset cod-ab-idn.")


def stream_download(url: str, dest: Path) -> tuple[str, int]:
    """Stream download a remote file while computing SHA-256 and byte count."""
    digest = hashlib.sha256()
    total_bytes = 0
    with (
        httpx.Client(
            follow_redirects=True,
            timeout=httpx.Timeout(connect=30.0, read=120.0, write=30.0, pool=30.0),
            headers={"User-Agent": USER_AGENT},
        ) as client,
        client.stream("GET", url) as resp,
    ):
        resp.raise_for_status()
        content_length = int(resp.headers.get("content-length", "0") or "0")
        with dest.open("wb") as out:
            last_report = 0
            for chunk in resp.iter_bytes(chunk_size=1024 * 1024):
                out.write(chunk)
                digest.update(chunk)
                total_bytes += len(chunk)
                if total_bytes - last_report >= 25 * 1024 * 1024:
                    pct = f" ({total_bytes * 100 // content_length}%)" if content_length else ""
                    print(f"  downloaded {total_bytes / (1024 * 1024):.1f} MB{pct}...", flush=True)
                    last_report = total_bytes
    return digest.hexdigest(), total_bytes


def find_vector_source(extract_dir: Path) -> Path:
    """Locate the extracted .gdb directory, .gpkg file, or directory containing .shp files."""
    gdbs = list(extract_dir.rglob("*.gdb"))
    if gdbs:
        return gdbs[0]
    gpkgs = list(extract_dir.rglob("*.gpkg"))
    if gpkgs:
        return gpkgs[0]
    return extract_dir


def match_admin_layers(vector_source: Path) -> dict[int, tuple[Path, str | None]]:
    """Discover ADM2, ADM3, and ADM4 layers inside a GDB/GPKG or shapefile directory."""
    found: dict[int, tuple[Path, str | None]] = {}

    if vector_source.suffix.lower() in (".gdb", ".gpkg"):
        raw_layers = pyogrio.list_layers(vector_source)
        layer_names = [str(row[0]) for row in raw_layers]
        print(f"  Discovered layers in {vector_source.name}: {layer_names}", flush=True)
        for level in (2, 3, 4):
            tokens = (f"adm{level}", f"admin{level}", f"admin_{level}", f"level{level}")
            for name in layer_names:
                lower = name.lower()
                if any(tok in lower for tok in tokens) and "line" not in lower and "point" not in lower:
                    found[level] = (vector_source, name)
                    break
    else:
        shps = list(vector_source.rglob("*.shp"))
        for level in (2, 3, 4):
            tokens = (f"adm{level}", f"admin{level}", f"admin_{level}")
            for shp in shps:
                lower = shp.stem.lower()
                if any(tok in lower for tok in tokens) and "line" not in lower and "point" not in lower:
                    found[level] = (shp, None)
                    break

    missing = [lvl for lvl in (2, 3, 4) if lvl not in found]
    if missing:
        raise RuntimeError(f"Could not find admin levels {missing} in {vector_source}")
    return found


def detect_column(columns: list[str], candidates: tuple[str, ...]) -> str:
    lower_map = {col.lower(): col for col in columns}
    for cand in candidates:
        if cand.lower() in lower_map:
            return lower_map[cand.lower()]
    for cand in candidates:
        for col_lower, original in lower_map.items():
            if cand.lower() in col_lower:
                return original
    raise KeyError(f"None of {candidates} found in columns {columns}")


def ensure_multipolygon(geom: Any) -> Any:
    if isinstance(geom, Polygon):
        return MultiPolygon([geom])
    return geom


def normalize_and_filter_layer(
    source_path: Path,
    layer_name: str | None,
    level: int,
) -> tuple[gpd.GeoDataFrame, dict[str, Any]]:
    """Read an HDX admin layer, filter to Karawang, validate CRS/geometries, normalize columns."""
    info = pyogrio.read_info(source_path, layer=layer_name)
    fields = list(info.get("fields", []))
    source_crs = info.get("crs")
    if not source_crs:
        raise ValueError(f"Layer {layer_name or source_path.name} has no CRS (rejected per ADR-006)")

    adm2_col = detect_column(fields, ("adm2_name", "adm2_en", "adm2_id", "wadmkk", "kab_kota"))
    adm1_col: str | None = None
    try:
        adm1_col = detect_column(fields, ("adm1_name", "adm1_en", "wadmpr", "provinsi"))
    except KeyError:
        adm1_col = None

    # Spatial index pushdown around West Java / Karawang (fast across GDB/GPKG/SHP, no OGR SQL dialect issues)
    karawang_search_bbox = (106.9, -6.8, 107.9, -5.8)
    print(
        f"  Reading ADM{level} ({layer_name or source_path.name}) via bbox pushdown + filter on '{adm2_col}'...",
        flush=True,
    )
    gdf = gpd.read_file(source_path, layer=layer_name, bbox=karawang_search_bbox)
    gdf = gdf.loc[gdf[adm2_col].astype(str).str.lower().str.contains(TARGET_REGENCY, na=False)].copy()

    if adm1_col is not None and len(gdf) > 0:
        prov_mask = gdf[adm1_col].astype(str).str.lower().apply(
            lambda val: any(tok in val for tok in TARGET_PROVINCE_TOKENS)
        )
        if prov_mask.any():
            gdf = gdf.loc[prov_mask].copy()

    if len(gdf) == 0:
        raise RuntimeError(f"No features matched '{TARGET_REGENCY}' in ADM{level}!")

    if gdf.crs is None:
        raise ValueError(f"Loaded GeoDataFrame for ADM{level} has no CRS.")

    original_crs_str = str(gdf.crs)
    if gdf.crs.to_epsg() != 4326:
        gdf = gdf.to_crs(epsg=4326)

    invalid_before = int((~gdf.geometry.is_valid).sum())
    if invalid_before > 0:
        gdf["geometry"] = gdf.geometry.apply(lambda g: make_valid(g) if not g.is_valid else g)
    invalid_after = int((~gdf.geometry.is_valid).sum())
    if invalid_after > 0:
        raise RuntimeError(f"ADM{level} still has {invalid_after} invalid geometries after make_valid.")

    gdf["geometry"] = gdf.geometry.apply(ensure_multipolygon)

    code_col = detect_column(
        list(gdf.columns),
        (f"adm{level}_pcode", f"adm{level}_code", f"adm{level}_id"),
    )
    name_col = detect_column(
        list(gdf.columns),
        (f"adm{level}_name", f"adm{level}_en", f"adm{level}_nam"),
    )
    parent_code_col = (
        detect_column(
            list(gdf.columns),
            (f"adm{level - 1}_pcode", f"adm{level - 1}_code", f"adm{level - 1}_id"),
        )
        if level > 1
        else None
    )

    level_label = {2: "regency", 3: "district", 4: "village"}[level]
    areas_m2 = gdf.to_crs(epsg=METRIC_EPSG).geometry.area

    normalized = gpd.GeoDataFrame(
        {
            "code": gdf[code_col].astype(str).str.strip(),
            "name": gdf[name_col].astype(str).str.strip(),
            "level": level_label,
            "parent_code": gdf[parent_code_col].astype(str).str.strip() if parent_code_col else None,
            "adm1_name": gdf[adm1_col].astype(str).str.strip() if adm1_col else "Jawa Barat",
            "adm2_name": gdf[adm2_col].astype(str).str.strip(),
            "area_m2": areas_m2.round(2),
            "area_km2": (areas_m2 / 1_000_000.0).round(4),
            "prototype_source": True,
        },
        geometry=gdf.geometry.values,
        crs="EPSG:4326",
    )

    qa = {
        "layer_source": layer_name or source_path.name,
        "feature_count": len(normalized),
        "source_crs": original_crs_str,
        "stored_crs_epsg": 4326,
        "metric_epsg": METRIC_EPSG,
        "total_area_km2": round(float(normalized["area_km2"].sum()), 2),
        "invalid_geometries_found": invalid_before,
        "invalid_geometries_repaired": invalid_before - invalid_after,
        "bbox_wgs84": [round(float(x), 6) for x in normalized.total_bounds],
        "code_column_source": code_col,
        "name_column_source": name_col,
    }
    return normalized, qa


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch PD-01 Karawang boundaries from HDX COD-AB.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/inbox/pd01_hdx_boundaries"),
        help="Destination folder for Karawang outputs and manifest.json",
    )
    args = parser.parse_args()

    out_dir: Path = args.output_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"[PD-01] Querying HDX CKAN metadata: {HDX_CKAN_URL}", flush=True)
    with httpx.Client(timeout=30.0, headers={"User-Agent": USER_AGENT}) as client:
        resp = client.get(HDX_CKAN_URL)
        resp.raise_for_status()
        pkg = resp.json()["result"]

    resource = pick_hdx_resource(pkg["resources"])
    download_url = str(resource["url"])
    resource_name = str(resource["name"])
    print(f"[PD-01] Selected HDX resource: {resource_name} ({download_url})", flush=True)

    downloaded_at = datetime.now(UTC).isoformat()

    with tempfile.TemporaryDirectory(prefix="fip_hdx_") as tmp_str:
        tmp_dir = Path(tmp_str)
        archive_path = tmp_dir / resource_name
        print(f"[PD-01] Streaming download to temp dir ({tmp_dir})...", flush=True)
        raw_sha256, raw_size_bytes = stream_download(download_url, archive_path)
        print(
            f"[PD-01] Downloaded {raw_size_bytes / (1024 * 1024):.2f} MB (sha256={raw_sha256[:16]}...)",
            flush=True,
        )

        extract_dir = tmp_dir / "extracted"
        extract_dir.mkdir()
        if archive_path.suffix.lower() == ".zip":
            print("[PD-01] Extracting archive in temp dir...", flush=True)
            with zipfile.ZipFile(archive_path, "r") as zf:
                zf.extractall(extract_dir)
            vector_source = find_vector_source(extract_dir)
        else:
            vector_source = archive_path

        layers = match_admin_layers(vector_source)
        gdfs: dict[int, gpd.GeoDataFrame] = {}
        layer_qa: dict[str, Any] = {}
        for level in (2, 3, 4):
            src_path, layer_name = layers[level]
            gdf, qa = normalize_and_filter_layer(src_path, layer_name, level)
            gdfs[level] = gdf
            layer_qa[f"adm{level}"] = qa
            print(
                f"  ADM{level}: {qa['feature_count']} features, "
                f"area={qa['total_area_km2']} km2, "
                f"repaired={qa['invalid_geometries_repaired']}",
                flush=True,
            )

    gpkg_path = out_dir / "karawang_admin_boundaries.gpkg"
    if gpkg_path.exists():
        gpkg_path.unlink()

    gdfs[2].to_file(gpkg_path, layer="adm2_regency", driver="GPKG")
    gdfs[3].to_file(gpkg_path, layer="adm3_districts", driver="GPKG")
    gdfs[4].to_file(gpkg_path, layer="adm4_villages", driver="GPKG")

    # Dissolved single-feature admin AOI GeoJSON for Colab N0 / GEE
    aoi_gdf = gdfs[2].dissolve().reset_index(drop=True)[["code", "name", "area_km2", "geometry"]]
    aoi_path = out_dir / "karawang_admin_aoi.geojson"
    aoi_gdf.to_file(aoi_path, driver="GeoJSON")

    # Districts GeoJSON for Colab N3 CHIRPS zonal rainfall
    districts_path = out_dir / "karawang_districts.geojson"
    gdfs[3][["code", "name", "parent_code", "area_km2", "geometry"]].to_file(
        districts_path, driver="GeoJSON"
    )

    artifacts = []
    for artifact_path, asset_type, notes in (
        (gpkg_path, "geopackage", "Layers: adm2_regency, adm3_districts, adm4_villages"),
        (aoi_path, "geojson", "Dissolved Kabupaten Karawang administrative AOI for GEE N0"),
        (districts_path, "geojson", "ADM3 kecamatan polygons for GEE N3 CHIRPS zonal stats"),
    ):
        artifacts.append(
            {
                "filename": artifact_path.name,
                "asset_type": asset_type,
                "crs_epsg": 4326,
                "sha256": sha256_file(artifact_path),
                "size_bytes": artifact_path.stat().st_size,
                "notes": notes,
            }
        )

    manifest = {
        "schema_version": "1.0",
        "dataset_id": "PD-01",
        "dataset_slug": "karawang-admin-boundaries-hdx-cod-ab",
        "region_code": "karawang",
        "prototype_source": True,
        "visibility": "internal",
        "data_origin": "reported",
        "source": {
            "provider": pkg.get("organization", {}).get("title", "OCHA / HDX"),
            "original_source": pkg.get("dataset_source", "BPS - Statistics Indonesia"),
            "dataset_title": pkg.get("title"),
            "dataset_page_url": HDX_PAGE_URL,
            "ckan_api_url": HDX_CKAN_URL,
            "resource_name": resource_name,
            "download_url": download_url,
            "resource_last_modified": resource.get("last_modified"),
            "dataset_date": pkg.get("dataset_date"),
            "license": pkg.get("license_title", "CC BY-IGO"),
            "license_url": pkg.get("license_url"),
            "raw_archive_sha256": raw_sha256,
            "raw_archive_size_bytes": raw_size_bytes,
        },
        "downloaded_at": downloaded_at,
        "qa_summary": layer_qa,
        "artifacts": artifacts,
        "limitations": (
            "Sumber publik non-resmi untuk prototype (HDX COD-AB Indonesia). "
            "Tidak boleh dipublikasikan sebagai batas resmi BIG/Kemendagri; "
            "wajib diganti (superseded) saat batas resmi BIG tersedia (ADR-035)."
        ),
    }

    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[PD-01] Done. Outputs written to {out_dir}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
