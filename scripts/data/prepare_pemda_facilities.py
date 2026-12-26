"""Prepare D-18 Hybrid Critical Facilities & Official Evacuation Points for Karawang.

Combines:
- Official Pemda / BPBD verified points (`verification_status='verified'`):
  1. `Kantor_Pemerintahan.shp` (31 points) -> `government_office`
  2. GDB `_3215_50KB_PT_SR_PRASARANALAIN_KABUPATENKARAWANG_2025` (`Tempat Evakuasi Bencana`, 8 points, BPBD 2020) -> `evacuation_site`
  3. `Gardu_Induk.shp` (6 points) & GDB `_3215_50KB_PT_SR_TRANSPORTASI_KABUPATENKARAWANG_2025`
     (Stasiun Penumpang, Terminal Penumpang, Pelabuhan, 20 points) -> `other`
- Supplemental OSM points (`verification_status='unverified'`) from `pd10_osm_facilities`:
  Health (hospital, puskesmas, clinic), schools, police, fire stations, plus non-duplicate
  government_office / evacuation_site (> 75 m from official verified Pemda points).

Outputs `data/inbox/d18_pemda_facilities/karawang_facilities_hybrid.gpkg` (layer: `critical_facilities`) + `manifest.json`.

Usage:
    uv run --project services/api python scripts/data/prepare_pemda_facilities.py
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import geopandas as gpd
import pyogrio
from shapely import force_2d
from shapely.geometry import Point

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data" / "data"
OSM_GPKG = REPO_ROOT / "data" / "inbox" / "pd10_osm_facilities" / "karawang_osm_facilities.gpkg"
GDB_PATH = DATA_DIR / "Basis Data Peta RTRW Kabupaten Karawang.gdb"
KANTOR_SHP = DATA_DIR / "a. Batas Administrasi" / "Kantor_Pemerintahan.shp"
GARDU_SHP = (
    DATA_DIR
    / "c) Jaringan Prasarana Eksisting"
    / "2) Jaringan Infrastruktur Energi dan Kelistrikan"
    / "e) Gardu Induk"
    / "Gardu_Induk.shp"
)
OUT_DIR = REPO_ROOT / "data" / "inbox" / "d18_pemda_facilities"
OUT_GPKG = OUT_DIR / "karawang_facilities_hybrid.gpkg"
OUT_MANIFEST = OUT_DIR / "manifest.json"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _clean(val: Any) -> str | None:
    if val is None:
        return None
    s = str(val).strip()
    if not s or s.lower() in {"nan", "none", "tidak ada"}:
        return None
    return s


def _to_pt2d(geom: Any) -> Point | None:
    if geom is None or geom.is_empty:
        return None
    g = force_2d(geom)
    if isinstance(g, Point):
        return g
    return g.representative_point()


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    official_records: list[dict[str, Any]] = []

    # 1. Official Government Offices
    kantor = pyogrio.read_dataframe(KANTOR_SHP).to_crs("EPSG:4326")
    for idx, r in kantor.iterrows():
        pt = _to_pt2d(r.geometry)
        if pt is None:
            continue
        name = _clean(r.get("OBJEK")) or _clean(r.get("UNSUR")) or "Kantor Pemerintahan"
        kec = _clean(r.get("KEC"))
        if kec and kec.lower() not in name.lower():
            name = f"{name} ({kec})"
        official_records.append(
            {
                "source_feature_id": f"pemda-kantor-{idx}",
                "name": name,
                "facility_type": "government_office",
                "verification_status": "verified",
                "source_origin": "Pemkab Karawang — Kantor_Pemerintahan.shp",
                "sub_type": _clean(r.get("KLASIFIKAS")) or "kantor_pemerintahan",
                "osm_amenity": None,
                "osm_healthcare": None,
                "osm_office": None,
                "geometry": pt,
            }
        )

    # 2. Official BPBD Evacuation Sites from RTRW 2025 GDB
    pras_pt = pyogrio.read_dataframe(
        GDB_PATH, layer="_3215_50KB_PT_SR_PRASARANALAIN_KABUPATENKARAWANG_2025"
    )
    evac = pras_pt[pras_pt["NAMOBJ"] == "Tempat Evakuasi Bencana"].to_crs("EPSG:4326")
    for idx, r in evac.iterrows():
        pt = _to_pt2d(r.geometry)
        if pt is None:
            continue
        remark = _clean(r.get("REMARK")) or "Titik Kumpul"
        official_records.append(
            {
                "source_feature_id": f"bpbd-evakuasi-{idx}",
                "name": f"Tempat Evakuasi Bencana — {remark} (#{idx})",
                "facility_type": "evacuation_site",
                "verification_status": "verified",
                "source_origin": _clean(r.get("SBDATA")) or "BPBD Kab. Karawang (2020)",
                "sub_type": "tempat_evakuasi_bencana",
                "osm_amenity": None,
                "osm_healthcare": None,
                "osm_office": None,
                "geometry": pt,
            }
        )

    # 3. Official Substations (Gardu Induk)
    gardu = pyogrio.read_dataframe(GARDU_SHP).to_crs("EPSG:4326")
    for idx, r in gardu.iterrows():
        pt = _to_pt2d(r.geometry)
        if pt is None:
            continue
        name = _clean(r.get("OBJEK")) or "Gardu Induk PLN"
        official_records.append(
            {
                "source_feature_id": f"pemda-gardu-{idx}",
                "name": name,
                "facility_type": "other",
                "verification_status": "verified",
                "source_origin": "Pemkab Karawang — Gardu_Induk.shp",
                "sub_type": "gardu_induk",
                "osm_amenity": None,
                "osm_healthcare": None,
                "osm_office": None,
                "geometry": pt,
            }
        )

    # 4. Official Transport Hubs (Stations, Terminals, Ports) from RTRW 2025 GDB
    trans_pt = pyogrio.read_dataframe(
        GDB_PATH, layer="_3215_50KB_PT_SR_TRANSPORTASI_KABUPATENKARAWANG_2025"
    )
    keep_trans = {
        "Stasiun Penumpang",
        "Terminal Penumpang Tipe A",
        "Terminal Penumpang Tipe C",
        "Pelabuhan Pengumpan Lokal",
        "Pelabuhan Perikanan Pantai",
        "Pelabuhan Sungai dan Danau Pengumpan",
    }
    hubs = trans_pt[trans_pt["NAMOBJ"].isin(keep_trans)].to_crs("EPSG:4326")
    for idx, r in hubs.iterrows():
        pt = _to_pt2d(r.geometry)
        if pt is None:
            continue
        namobj = _clean(r.get("NAMOBJ")) or "Simpul Transportasi"
        remark = _clean(r.get("REMARK"))
        name = f"{namobj} — {remark}" if remark else namobj
        official_records.append(
            {
                "source_feature_id": f"rtrw2025-trans-{idx}",
                "name": name,
                "facility_type": "other",
                "verification_status": "verified",
                "source_origin": _clean(r.get("SBDATA")) or "RTRW Kab. Karawang (2025)",
                "sub_type": namobj,
                "osm_amenity": None,
                "osm_healthcare": None,
                "osm_office": None,
                "geometry": pt,
            }
        )

    gdf_official = gpd.GeoDataFrame(official_records, crs="EPSG:4326")
    gdf_official_m = gdf_official.to_crs("EPSG:32748")

    # 5. Merge supplemental OSM facilities (health, schools, police, fire, non-duplicate gov/evac)
    osm_records: list[dict[str, Any]] = []
    deduped_osm = 0
    if OSM_GPKG.is_file():
        osm = gpd.read_file(OSM_GPKG, layer="critical_facilities").to_crs("EPSG:4326")
        osm_m = osm.to_crs("EPSG:32748")
        for idx, r in osm.iterrows():
            ftype = (_clean(r.get("facility_type")) or "other").lower()
            if ftype in {"government_office", "evacuation_site"}:
                sub_off = gdf_official_m[gdf_official_m["facility_type"] == ftype]
                if not sub_off.empty:
                    min_dist = float(sub_off.geometry.distance(osm_m.geometry.iloc[idx]).min())
                    if min_dist <= 75.0:
                        deduped_osm += 1
                        continue
            pt = _to_pt2d(r.geometry)
            if pt is None:
                continue
            osm_records.append(
                {
                    "source_feature_id": _clean(r.get("source_feature_id")) or f"osm-fac-{idx}",
                    "name": _clean(r.get("name")),
                    "facility_type": ftype,
                    "verification_status": "unverified",
                    "source_origin": "OpenStreetMap contributors (pelengkap)",
                    "sub_type": None,
                    "osm_amenity": _clean(r.get("osm_amenity")),
                    "osm_healthcare": _clean(r.get("osm_healthcare")),
                    "osm_office": _clean(r.get("osm_office")),
                    "geometry": pt,
                }
            )

    gdf_all = gpd.GeoDataFrame(official_records + osm_records, crs="EPSG:4326")
    if OUT_GPKG.exists():
        OUT_GPKG.unlink()
    gdf_all.to_file(OUT_GPKG, layer="critical_facilities", driver="GPKG")

    counts_by_type = gdf_all["facility_type"].value_counts().to_dict()
    counts_by_ver = gdf_all["verification_status"].value_counts().to_dict()

    manifest = {
        "schema_version": "1.0",
        "dataset_id": "D-18",
        "dataset_slug": "karawang-critical-facilities-hybrid",
        "region_code": "karawang",
        "prototype_source": True,
        "visibility": "internal",
        "data_origin": "reported",
        "source": {
            "provider": "Pemkab Karawang / BPBD (RTRW 2025) + Pelengkap OpenStreetMap",
            "dataset_title": "Fasilitas Penting & Titik Evakuasi Karawang (Resmi Pemda/BPBD + OSM)",
            "description": (
                "Gabungan fasilitas resmi terverifikasi (31 kantor pemerintahan, 8 tempat evakuasi "
                "bencana BPBD, 6 gardu induk, 20 simpul transportasi RTRW 2025) dengan pelengkap "
                "faskes, sekolah, polisi, dan pemadam kebakaran dari OSM (unverified)."
            ),
            "source_type": "file_delivery",
            "source_reference": "D-18 · RTRW 2025 / BPBD + pelengkap PD-10 OSM",
            "citation": "Pemkab Karawang & BPBD (RTRW 2025); © OpenStreetMap contributors.",
            "license": "Internal Pemkab Karawang & ODbL 1.0 (pelengkap OSM)",
        },
        "downloaded_at": datetime.now(UTC).isoformat(),
        "qa_summary": {
            "feature_count": len(gdf_all),
            "official_verified_count": len(official_records),
            "osm_supplemental_count": len(osm_records),
            "osm_deduplicated_within_75m": deduped_osm,
            "counts_by_facility_type": counts_by_type,
            "counts_by_verification_status": counts_by_ver,
            "stored_crs_epsg": 4326,
        },
        "artifacts": [
            {
                "filename": OUT_GPKG.name,
                "asset_type": "geopackage",
                "crs_epsg": 4326,
                "sha256": _sha256(OUT_GPKG),
                "size_bytes": OUT_GPKG.stat().st_size,
                "notes": "Layer: critical_facilities (verified Pemda/BPBD + unverified OSM)",
            }
        ],
        "limitations": (
            "Dataset bersifat hibrida: kantor pemerintahan, titik evakuasi BPBD, gardu induk, dan "
            "simpul transportasi berstatus 'verified' dari RTRW 2025; sementara rumah sakit, "
            "puskesmas, klinik, dan sekolah masih bersumber dari OSM ('unverified') menunggu data "
            "resmi Dinkes dan Disdik."
        ),
    }
    OUT_MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"[OK] Prepared D-18: {len(gdf_all)} features "
        f"(verified={len(official_records)}, osm={len(osm_records)}, deduped={deduped_osm})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
