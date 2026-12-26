"""Prepare D-14 & D-15 Official RTRW 2025 Land Context Polygons (KP2B/Sawah & Tambak/Pesisir).

Reads `Basis Data Peta RTRW Kabupaten Karawang.gdb` layer `_3215_50KB_AR_PR_KABUPATENKARAWANG_2025`
using `OGR_ORGANIZE_POLYGONS=SKIP` + `force_2d` + `make_valid` for fast, clean 2D polygons:
- `aquaculture` (D-15): Kawasan Perikanan Budi Daya + Kawasan Pergaraman
- `cropland_kp2b` (D-14): KP2B_2 == 'K02A' OR Kawasan Tanaman Pangan
- `builtup_rtrw`: Kawasan Permukiman Perkotaan, Permukiman Perdesaan, Peruntukan Industri

Outputs `data/inbox/d14_d15_rtrw_land_context/karawang_rtrw2025_land_context.gpkg` + `manifest.json`.

Usage:
    uv run --project services/api python scripts/data/prepare_pemda_land_context.py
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
from shapely import force_2d, make_valid
from shapely.geometry import MultiPolygon, Polygon

REPO_ROOT = Path(__file__).resolve().parents[2]
GDB_PATH = REPO_ROOT / "data" / "data" / "Basis Data Peta RTRW Kabupaten Karawang.gdb"
OUT_DIR = REPO_ROOT / "data" / "inbox" / "d14_d15_rtrw_land_context"
OUT_GPKG = OUT_DIR / "karawang_rtrw2025_land_context.gpkg"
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


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    raw = pyogrio.read_dataframe(
        GDB_PATH, layer="_3215_50KB_AR_PR_KABUPATENKARAWANG_2025"
    )
    raw = raw.to_crs("EPSG:4326")

    records: list[dict[str, Any]] = []
    for idx, r in raw.iterrows():
        namobj = str(r.get("NAMOBJ") or "").strip()
        kp2b = str(r.get("KP2B_2") or "").strip()

        zone_class: str | None = None
        if namobj in {"Kawasan Perikanan Budi Daya", "Kawasan Pergaraman"}:
            zone_class = "aquaculture"
        elif kp2b == "K02A" or namobj == "Kawasan Tanaman Pangan":
            zone_class = "cropland_kp2b"
        elif namobj in {
            "Kawasan Permukiman Perkotaan",
            "Kawasan Permukiman Perdesaan",
            "Kawasan Peruntukan Industri",
        }:
            zone_class = "builtup_rtrw"

        if zone_class is None:
            continue

        geom = _to_multipolygon_2d(r.geometry)
        if geom is None:
            continue

        records.append(
            {
                "source_feature_id": f"rtrw2025-pr-{idx}",
                "zone_class": zone_class,
                "namobj": namobj,
                "kp2b_code": kp2b if kp2b and kp2b != "Tidak Ada" else None,
                "wadmkc": str(r.get("WADMKC") or "").strip() or None,
                "geometry": geom,
            }
        )

    gdf = gpd.GeoDataFrame(records, crs="EPSG:4326")
    gdf["area_ha_calc"] = (gdf.to_crs("EPSG:32748").geometry.area / 10000.0).round(2)

    if OUT_GPKG.exists():
        OUT_GPKG.unlink()
    gdf.to_file(OUT_GPKG, layer="land_context", driver="GPKG")

    counts = gdf["zone_class"].value_counts().to_dict()
    area_by_class = (
        gdf.groupby("zone_class")["area_ha_calc"].sum().round(2).to_dict()
    )

    manifest = {
        "schema_version": "1.0",
        "dataset_id": "D-14-15",
        "dataset_slug": "karawang-rtrw2025-land-context",
        "region_code": "karawang",
        "prototype_source": False,
        "visibility": "internal",
        "data_origin": "reported",
        "source": {
            "provider": "Pemerintah Kabupaten Karawang — Basis Data Peta RTRW 2025 (1:50.000)",
            "dataset_title": "Konteks Lahan Resmi RTRW 2025 (KP2B Sawah, Tambak Pesisir, Permukiman)",
            "description": (
                "Poligon resmi Pola Ruang RTRW Kabupaten Karawang 2025 untuk pemisahan konteks "
                "lahan sawah/KP2B (D-14), tambak/perikanan budi daya & pergaraman pesisir (D-15), "
                "serta kawasan permukiman & industri."
            ),
            "source_type": "file_delivery",
            "source_reference": "D-14 & D-15 · Basis Data Peta RTRW Kabupaten Karawang 2025 (_3215_50KB_AR_PR)",
            "citation": "Pemerintah Kabupaten Karawang, Basis Data Peta RTRW 2025 (skala 1:50.000).",
            "license": "Internal Pemerintah Daerah Kabupaten Karawang",
        },
        "downloaded_at": datetime.now(UTC).isoformat(),
        "qa_summary": {
            "feature_count": len(gdf),
            "counts_by_zone_class": counts,
            "area_ha_by_zone_class": area_by_class,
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
                "notes": "Layer: land_context (aquaculture, cropland_kp2b, builtup_rtrw; 2D EPSG:4326)",
            }
        ],
        "limitations": (
            "Pola ruang RTRW 1:50.000 merepresentasikan rencana/penetapan kawasan (KP2B, perikanan "
            "budi daya, permukiman), bukan tutupan lahan aktual harian; dipakai bersama WorldCover "
            "untuk mengurangi false positive sawah dan tambak pesisir pada deteksi Sentinel-1."
        ),
    }
    OUT_MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[OK] Prepared D-14/D-15: {len(gdf)} polygons ({counts}), area_ha={area_by_class}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
