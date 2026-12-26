"""Prepare D-09 & D-22 Official Hydrology (BIG RBI 25K Rivers + DPUPR Irrigation & Drainage).

Combines:
1. BIG RBI 1:25.000 Rivers (`Sungai_RBI25K.shp`, 2,761 segments) -> river / stream
2. RTRW 2025 GDB `_3215_50KB_LN_SR_SDA_KABUPATENKARAWANG_2025` (2,525 irrigation & flood-control lines, DPUPR 2020) -> canal
3. RTRW 2025 GDB `_3215_50KB_LN_SR_PRASARANALAIN_KABUPATENKARAWANG_2025` filtered strictly to
   `Jaringan Drainase Primer` & `Jaringan Drainase Sekunder` (388 lines, DPUPR 2022 / Masterplan Drainase) -> drain

Outputs `data/inbox/d09_pemda_hydrology/karawang_rivers_rbi_dpupr.gpkg` (layer: `rivers`) + `manifest.json`.

Usage:
    uv run --project services/api python scripts/data/prepare_pemda_hydrology.py
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import geopandas as gpd
import pyogrio
from shapely import force_2d, make_valid
from shapely.geometry import LineString, MultiLineString

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data" / "data"
RBI_RIVERS = (
    DATA_DIR
    / "c) Jaringan Prasarana Eksisting"
    / "4) Jaringan Sumber Daya Air"
    / "a) Sumber Air"
    / "Sungai_RBI25K.shp"
)
GDB_PATH = DATA_DIR / "Basis Data Peta RTRW Kabupaten Karawang.gdb"
OUT_DIR = REPO_ROOT / "data" / "inbox" / "d09_pemda_hydrology"
OUT_GPKG = OUT_DIR / "karawang_rivers_rbi_dpupr.gpkg"
OUT_MANIFEST = OUT_DIR / "manifest.json"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _clean_text(val: Any) -> str | None:
    if val is None:
        return None
    s = str(val).strip()
    if not s or s.lower() in {"nan", "none", "tidak ada"}:
        return None
    return s


def _to_2d_lines(geom: Any) -> MultiLineString | None:
    if geom is None or geom.is_empty:
        return None
    g = make_valid(force_2d(geom))
    if isinstance(g, LineString) and len(g.coords) >= 2:
        return MultiLineString([g])
    if isinstance(g, MultiLineString):
        parts = [ln for ln in g.geoms if not ln.is_empty and len(ln.coords) >= 2]
        return MultiLineString(parts) if parts else None
    parts = [
        p
        for p in getattr(g, "geoms", [])
        if isinstance(p, LineString) and not p.is_empty and len(p.coords) >= 2
    ]
    return MultiLineString(parts) if parts else None


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []

    # 1. BIG RBI 25K Rivers
    rbi = pyogrio.read_dataframe(RBI_RIVERS).to_crs("EPSG:4326")
    for idx, r in rbi.iterrows():
        geom = _to_2d_lines(r.geometry)
        if geom is None:
            continue
        remark = _clean_text(r.get("REMARK")) or ""
        name = _clean_text(r.get("NAMOBJ"))
        rclass = "river" if remark.lower() == "sungai" or (name and "citarum" in name.lower()) else "stream"
        records.append(
            {
                "source_feature_id": f"rbi25k-sungai-{idx}",
                "name": name,
                "river_class": rclass,
                "source_layer": "Sungai_RBI25K",
                "source_authority": "BIG Peta RBI 1:25.000",
                "intermittent": None,
                "width": None,
                "geometry": geom,
            }
        )

    # 2. RTRW 2025 GDB Irrigation & Flood Control (DPUPR 2020)
    sda = pyogrio.read_dataframe(
        GDB_PATH, layer="_3215_50KB_LN_SR_SDA_KABUPATENKARAWANG_2025"
    ).to_crs("EPSG:4326")
    for idx, r in sda.iterrows():
        geom = _to_2d_lines(r.geometry)
        if geom is None:
            continue
        namobj = _clean_text(r.get("NAMOBJ")) or "Saluran Irigasi"
        remark = _clean_text(r.get("REMARK"))
        label = f"{namobj} ({remark})" if remark and remark.lower() not in namobj.lower() else namobj
        rclass = "river" if "pengendalian banjir" in namobj.lower() else "canal"
        records.append(
            {
                "source_feature_id": f"rtrw2025-sda-{idx}",
                "name": label,
                "river_class": rclass,
                "source_layer": "_3215_50KB_LN_SR_SDA_KABUPATENKARAWANG_2025",
                "source_authority": _clean_text(r.get("SBDATA")) or "DPUPR Kab. Karawang (2020)",
                "intermittent": None,
                "width": None,
                "geometry": geom,
            }
        )

    # 3. RTRW 2025 GDB Primary & Secondary Drainage ONLY (exclude 10,680 PDAM pipes!)
    pras = pyogrio.read_dataframe(
        GDB_PATH, layer="_3215_50KB_LN_SR_PRASARANALAIN_KABUPATENKARAWANG_2025"
    )
    drain_mask = pras["NAMOBJ"].isin(["Jaringan Drainase Primer", "Jaringan Drainase Sekunder"])
    drains = pras.loc[drain_mask].to_crs("EPSG:4326")
    for idx, r in drains.iterrows():
        geom = _to_2d_lines(r.geometry)
        if geom is None:
            continue
        namobj = _clean_text(r.get("NAMOBJ")) or "Jaringan Drainase"
        remark = _clean_text(r.get("REMARK"))
        label = f"{namobj} — {remark}" if remark else namobj
        records.append(
            {
                "source_feature_id": f"rtrw2025-drain-{idx}",
                "name": label,
                "river_class": "drain",
                "source_layer": "_3215_50KB_LN_SR_PRASARANALAIN_KABUPATENKARAWANG_2025",
                "source_authority": _clean_text(r.get("SBDATA")) or "DPUPR Kab. Karawang (2022)",
                "intermittent": None,
                "width": None,
                "geometry": geom,
            }
        )

    gdf = gpd.GeoDataFrame(records, crs="EPSG:4326")
    if OUT_GPKG.exists():
        OUT_GPKG.unlink()
    gdf.to_file(OUT_GPKG, layer="rivers", driver="GPKG")

    counts_by_class = gdf["river_class"].value_counts().to_dict()
    total_km = round(float(gdf.to_crs("EPSG:32748").geometry.length.sum() / 1000.0), 2)

    manifest = {
        "schema_version": "1.0",
        "dataset_id": "D-09",
        "dataset_slug": "karawang-rivers-rbi-dpupr",
        "region_code": "karawang",
        "prototype_source": False,
        "visibility": "internal",
        "data_origin": "reported",
        "source": {
            "provider": "BIG (Peta RBI 1:25.000) & DPUPR Kabupaten Karawang (RTRW 2025)",
            "dataset_title": "Jaringan Sungai RBI 25K, Irigasi & Drainase Resmi Karawang",
            "description": (
                "Gabungan jaringan sungai Peta RBI 1:25.000 BIG, jaringan irigasi primer/sekunder/"
                "tersier DPUPR (2020), serta jaringan drainase primer/sekunder DPUPR & Masterplan "
                "Drainase Karawang (RTRW 2025)."
            ),
            "source_type": "file_delivery",
            "source_reference": "D-09 & D-22 · Sungai_RBI25K + Basis Data RTRW Karawang 2025",
            "citation": "BIG Peta RBI 1:25.000; DPUPR Kabupaten Karawang (RTRW 2025).",
            "license": "Internal Pemerintah Daerah Kabupaten Karawang / BIG RBI",
        },
        "downloaded_at": datetime.now(UTC).isoformat(),
        "qa_summary": {
            "feature_count": len(gdf),
            "counts_by_river_class": counts_by_class,
            "total_length_km": total_km,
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
                "notes": "Layer: rivers (BIG RBI 25K + DPUPR Irrigation + DPUPR Drainage, 2D)",
            }
        ],
        "limitations": (
            "Tidak mencakup dimensi penampang sungai (cross-section) maupun jaringan pipa air "
            "minum PDAM (dikecualikan). Sebagian besar alur sungai kecil RBI tidak memiliki nama."
        ),
    }
    OUT_MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[OK] Prepared D-09/D-22: {len(gdf)} features ({counts_by_class}), {total_km} km")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
