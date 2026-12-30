"""Prepare Official RTRW 2025 Sempadan Sungai Polygons (KSMPDN = K09B).

Reads `Basis Data Peta RTRW Kabupaten Karawang.gdb` layer `_3215_50KB_AR_PR_KABUPATENKARAWANG_2025`,
filters `KSMPDN == 'K09B'` (Sempadan Sungai, 1,296 features across all 30 kecamatan), and writes:
1. `karawang_rtrw2025_sempadan_sungai.gpkg` (full-precision 2D EPSG:4326 MultiPolygons for exact
   EPSG:32748 intersection against inundation hotspots)
2. `karawang_rtrw2025_sempadan_sungai_display.geojson` (topology-preserving simplified ~12 m for
   fast MapLibre web rendering and click inspection)
3. `manifest.json` with SHA-256 checksums and official RTRW 2025 metadata.

Usage:
    python scripts/data/prepare_pemda_sempadan_sungai.py
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

os.environ["OGR_ORGANIZE_POLYGONS"] = "SKIP"

import geopandas as gpd
import pyogrio
from shapely import force_2d, make_valid, set_precision
from shapely.geometry import MultiPolygon, Polygon, mapping

REPO_ROOT = Path(__file__).resolve().parents[2]
GDB_PATH = REPO_ROOT / "data" / "data" / "Basis Data Peta RTRW Kabupaten Karawang.gdb"
OUT_DIR = REPO_ROOT / "data" / "inbox" / "d14_rtrw_sempadan_sungai"
OUT_GPKG = OUT_DIR / "karawang_rtrw2025_sempadan_sungai.gpkg"
OUT_GEOJSON = OUT_DIR / "karawang_rtrw2025_sempadan_sungai_display.geojson"
OUT_MANIFEST = OUT_DIR / "manifest.json"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _to_multipolygon_2d(geom: Any) -> MultiPolygon | None:
    if geom is None or geom.is_empty:
        return None
    g = make_valid(force_2d(geom))
    if isinstance(g, Polygon) and not g.is_empty:
        return MultiPolygon([g])
    if isinstance(g, MultiPolygon):
        parts = [p for p in g.geoms if not p.is_empty]
        return MultiPolygon(parts) if parts else None
    parts: list[Polygon] = []
    for p in getattr(g, "geoms", []):
        if isinstance(p, Polygon) and not p.is_empty:
            parts.append(p)
        elif isinstance(p, MultiPolygon):
            parts.extend(sp for sp in p.geoms if not sp.is_empty)
    return MultiPolygon(parts) if parts else None


def _round_coords(obj: Any, digits: int = 5) -> Any:
    if isinstance(obj, float):
        return round(obj, digits)
    if isinstance(obj, (list, tuple)):
        return [_round_coords(x, digits) for x in obj]
    return obj


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    raw = pyogrio.read_dataframe(
        GDB_PATH, layer="_3215_50KB_AR_PR_KABUPATENKARAWANG_2025"
    )
    raw = raw[raw["KSMPDN"] == "K09B"].to_crs("EPSG:4326").copy()

    records: list[dict[str, Any]] = []
    for idx, r in raw.iterrows():
        geom = _to_multipolygon_2d(r.geometry)
        if geom is None:
            continue
        remark_raw = str(r.get("REMARK") or "").strip()
        records.append(
            {
                "source_feature_id": f"rtrw2025-k09b-{idx}",
                "ksmpdn_code": "K09B",
                "sempadan_label": "Sempadan Sungai",
                "pola_ruang": str(r.get("NAMOBJ") or "").strip() or "Kawasan Sempadan Sungai",
                "wadmkc": str(r.get("WADMKC") or "").strip() or None,
                "remark": remark_raw if remark_raw and remark_raw != "Tidak Ada" else None,
                "geometry": geom,
            }
        )

    gdf = gpd.GeoDataFrame(records, crs="EPSG:4326")
    gdf["area_ha_calc"] = (gdf.to_crs("EPSG:32748").geometry.area / 10000.0).round(2)

    if OUT_GPKG.exists():
        OUT_GPKG.unlink()
    gdf.to_file(OUT_GPKG, layer="sempadan_sungai", driver="GPKG")

    # Build lightweight display GeoJSON (~12 m tolerance, 5 decimal coords) for fast MapLibre rendering
    display_features: list[dict[str, Any]] = []
    for _, row in gdf.iterrows():
        simp = row.geometry.simplify(0.00012, preserve_topology=True)
        simp = make_valid(set_precision(simp, 0.00001))
        if simp.is_empty:
            simp = row.geometry
        geom_dict = mapping(simp)
        geom_dict["coordinates"] = _round_coords(geom_dict["coordinates"], 5)
        display_features.append(
            {
                "type": "Feature",
                "id": row["source_feature_id"],
                "properties": {
                    "id": row["source_feature_id"],
                    "ksmpdn_code": row["ksmpdn_code"],
                    "sempadan_label": row["sempadan_label"],
                    "pola_ruang": row["pola_ruang"],
                    "wadmkc": row["wadmkc"],
                    "remark": row["remark"],
                    "area_ha_calc": float(row["area_ha_calc"]),
                    "data_origin": "reported",
                    "prototype_source": False,
                },
                "geometry": geom_dict,
            }
        )

    fc = {"type": "FeatureCollection", "features": display_features}
    OUT_GEOJSON.write_text(json.dumps(fc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    total_ha = round(float(gdf["area_ha_calc"].sum()), 2)
    kec_count = int(gdf["wadmkc"].dropna().nunique())
    top_pola = gdf["pola_ruang"].value_counts().head(8).to_dict()

    manifest = {
        "schema_version": "1.0",
        "dataset_id": "D-14-SEMPADAN",
        "dataset_slug": "karawang-rtrw2025-sempadan-sungai",
        "region_code": "karawang",
        "prototype_source": False,
        "visibility": "internal",
        "data_origin": "reported",
        "source": {
            "provider": "Pemerintah Kabupaten Karawang — Rencana Pola Ruang RTRW 2025 (1:50.000)",
            "dataset_title": "Sempadan Sungai (RTRW 2025)",
            "description": (
                "Poligon resmi Ketentuan Khusus Kawasan Sempadan Sungai (KSMPDN = K09B) dari "
                "Rencana Pola Ruang RTRW Kabupaten Karawang 2025 pada 30 kecamatan. Menggantikan "
                "indikator jarak sungai generik sebagai rujukan tata ruang resmi."
            ),
            "source_type": "file_delivery",
            "source_reference": "RTRW 2025 · _3215_50KB_AR_PR_KABUPATENKARAWANG_2025 (KSMPDN=K09B)",
            "citation": "Pemerintah Kabupaten Karawang, Basis Data Peta RTRW 2025 (skala 1:50.000).",
            "license": "Internal Pemerintah Daerah Kabupaten Karawang",
        },
        "downloaded_at": datetime.now(UTC).isoformat(),
        "qa_summary": {
            "feature_count": len(gdf),
            "total_area_ha": total_ha,
            "kecamatan_count": kec_count,
            "top_pola_ruang": top_pola,
            "stored_crs_epsg": 4326,
            "metric_epsg": 32748,
        },
        "artifacts": [
            {
                "filename": OUT_GPKG.name,
                "asset_type": "geopackage",
                "crs_epsg": 4326,
                "sha256": _sha256(OUT_GPKG),
                "size_bytes": OUT_GPKG.stat().st_size,
                "notes": "Layer: sempadan_sungai (KSMPDN=K09B full precision 2D EPSG:4326)",
            },
            {
                "filename": OUT_GEOJSON.name,
                "asset_type": "geojson",
                "crs_epsg": 4326,
                "sha256": _sha256(OUT_GEOJSON),
                "size_bytes": OUT_GEOJSON.stat().st_size,
                "notes": "Display GeoJSON simplified ~12 m for MapLibre rendering",
            },
        ],
        "limitations": (
            "Zona Sempadan Sungai RTRW 2025 (skala 1:50.000) merepresentasikan penetapan regulasi "
            "tata ruang kawasan sempadan, bukan batas fisik genangan hidrodinamika atau batas "
            "kepemilikan persil skala kadastral."
        ),
    }
    OUT_MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"[OK] Prepared Sempadan Sungai (K09B): {len(gdf)} features | {total_ha:,.2f} ha | "
        f"{kec_count} kecamatan | GPKG={OUT_GPKG.stat().st_size/1024/1024:.2f} MB | "
        f"GeoJSON={OUT_GEOJSON.stat().st_size/1024/1024:.2f} MB"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
