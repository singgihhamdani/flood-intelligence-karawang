"""Prepare D-01 Official Pemda/Ajudikasi Administrative Boundaries for Karawang.

Reads `data/data/a. Batas Administrasi/BATAS_ADMINISTRASI_AR.shp` (310 polygons:
309 Desa/Kelurahan + 1 `Area Tidak Terdefinisi` in Kec. Pangkalan), deterministically
joins canonical BPS/COD-AB codes from `data/inbox/pd01_hdx_boundaries/karawang_admin_boundaries.gpkg`
using normalized (Kecamatan, Desa) matching + same-district spatial IoU fallback,
strips Z dimensions to 2D, writes `adm2_regency`, `adm3_districts`, and `adm4_villages`
to `data/inbox/d01_pemda_boundaries/karawang_admin_ajudikasi.gpkg`, and generates `manifest.json`.

Usage:
    uv run --project services/api python scripts/data/prepare_pemda_admin.py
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
from shapely.geometry import MultiPolygon, Polygon
from shapely.ops import unary_union

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_SHP = REPO_ROOT / "data" / "data" / "a. Batas Administrasi" / "BATAS_ADMINISTRASI_AR.shp"
REF_GPKG = REPO_ROOT / "data" / "inbox" / "pd01_hdx_boundaries" / "karawang_admin_boundaries.gpkg"
OUT_DIR = REPO_ROOT / "data" / "inbox" / "d01_pemda_boundaries"
OUT_GPKG = OUT_DIR / "karawang_admin_ajudikasi.gpkg"
OUT_MANIFEST = OUT_DIR / "manifest.json"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _norm(value: Any) -> str:
    return "".join(ch for ch in str(value or "").lower() if ch.isalnum())


def _to_multipolygon_2d(geom: Any) -> MultiPolygon:
    g = make_valid(force_2d(geom))
    if isinstance(g, Polygon):
        return MultiPolygon([g])
    if isinstance(g, MultiPolygon):
        return g
    polys = [p for p in getattr(g, "geoms", []) if isinstance(p, (Polygon, MultiPolygon))]
    flat: list[Polygon] = []
    for p in polys:
        if isinstance(p, Polygon):
            flat.append(p)
        else:
            flat.extend(p.geoms)
    return MultiPolygon(flat)


def main() -> int:
    if not SRC_SHP.is_file():
        raise FileNotFoundError(f"Missing source shapefile: {SRC_SHP}")
    if not REF_GPKG.is_file():
        raise FileNotFoundError(f"Missing reference code GPKG: {REF_GPKG}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    raw = pyogrio.read_dataframe(SRC_SHP)
    if raw.crs is None:
        raise ValueError("Source shapefile has no CRS.")
    raw["geometry"] = raw.geometry.apply(_to_multipolygon_2d)
    raw = raw.to_crs("EPSG:4326")

    ref_regency = gpd.read_file(REF_GPKG, layer="adm2_regency").to_crs("EPSG:4326")
    ref_districts = gpd.read_file(REF_GPKG, layer="adm3_districts").to_crs("EPSG:4326")
    ref_villages = gpd.read_file(REF_GPKG, layer="adm4_villages").to_crs("EPSG:4326")

    regency_code = str(ref_regency.iloc[0]["code"])
    regency_name = str(ref_regency.iloc[0]["name"])

    # Build district lookup: normalized name -> (code, canonical_name)
    dist_by_norm: dict[str, tuple[str, str]] = {
        _norm(r["name"]): (str(r["code"]), str(r["name"]))
        for _, r in ref_districts.iterrows()
    }
    dist_name_by_code = {str(r["code"]): str(r["name"]) for _, r in ref_districts.iterrows()}

    # Build village lookup: (norm_dist, norm_village) -> row
    ref_v_metric = ref_villages.to_crs("EPSG:32748")
    v_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    v_by_parent: dict[str, list[dict[str, Any]]] = {}
    for idx, r in ref_villages.iterrows():
        pcode = str(r["parent_code"])
        dname = dist_name_by_code[pcode]
        rec = {
            "code": str(r["code"]),
            "name": str(r["name"]),
            "parent_code": pcode,
            "geom_m": ref_v_metric.geometry.iloc[idx],
        }
        v_by_key[(_norm(dname), _norm(r["name"]))] = rec
        v_by_parent.setdefault(pcode, []).append(rec)

    raw_metric = raw.to_crs("EPSG:32748")
    used_codes: set[str] = set()
    village_rows: list[dict[str, Any]] = []
    non_village_rows: list[dict[str, Any]] = []
    spatial_fallback_matches: list[dict[str, Any]] = []

    for idx, r in raw.iterrows():
        raw_kec = str(r["WADMKC"]).strip()
        raw_desa = str(r["WADMKD"]).strip()
        remark = str(r.get("REMARK") or "").strip()

        if _norm(raw_desa) == "areatidakterdefinisi":
            non_village_rows.append(
                {
                    "objectid": int(r.get("OBJECTID", 0)),
                    "kecamatan": raw_kec,
                    "desa": raw_desa,
                    "geometry": r.geometry,
                }
            )
            continue

        dist_match = dist_by_norm.get(_norm(raw_kec))
        if dist_match is None:
            raise ValueError(f"Unmatched district name: {raw_kec}")
        dist_code, dist_canon = dist_match

        matched = v_by_key.get((_norm(dist_canon), _norm(raw_desa)))
        match_method = "exact_normalized_name"

        if matched is None:
            # Deterministic same-district spatial IoU match
            geom_m = raw_metric.geometry.iloc[idx]
            best_iou = -1.0
            best_rec: dict[str, Any] | None = None
            for cand in v_by_parent[dist_code]:
                if cand["code"] in used_codes:
                    continue
                inter = geom_m.intersection(cand["geom_m"]).area
                union = geom_m.union(cand["geom_m"]).area
                iou = (inter / union) if union > 0 else 0.0
                if iou > best_iou:
                    best_iou = iou
                    best_rec = cand
            if best_rec is None or best_iou < 0.50:
                raise ValueError(
                    f"Failed spatial IoU match for ({raw_kec}, {raw_desa}): best_iou={best_iou:.3f}"
                )
            matched = best_rec
            match_method = f"spatial_iou:{best_iou:.3f}"
            spatial_fallback_matches.append(
                {
                    "kecamatan": dist_canon,
                    "ajudikasi_name": raw_desa,
                    "canonical_name": matched["name"],
                    "code": matched["code"],
                    "iou": round(best_iou, 4),
                }
            )

        if matched["code"] in used_codes:
            raise ValueError(f"Duplicate village code assignment: {matched['code']}")
        used_codes.add(matched["code"])

        village_rows.append(
            {
                "code": matched["code"],
                "name": raw_desa,
                "canonical_name_ref": matched["name"],
                "level": "village",
                "parent_code": dist_code,
                "district_name": dist_canon,
                "remark": remark or "Ajudikasi 2015",
                "code_match_method": match_method,
                "geometry": r.geometry,
            }
        )

    if len(village_rows) != 309:
        raise ValueError(f"Expected 309 villages, got {len(village_rows)}")

    gdf_villages = gpd.GeoDataFrame(village_rows, crs="EPSG:4326")

    # Dissolve districts (including non-village polygon in its parent district so AOI has no hole)
    district_geoms_by_code: dict[str, list[Any]] = {}
    for _, vr in gdf_villages.iterrows():
        district_geoms_by_code.setdefault(str(vr["parent_code"]), []).append(vr.geometry)
    for nvr in non_village_rows:
        dcode, _ = dist_by_norm[_norm(nvr["kecamatan"])]
        district_geoms_by_code.setdefault(dcode, []).append(nvr["geometry"])

    district_rows: list[dict[str, Any]] = []
    for dcode, dname in sorted(dist_name_by_code.items()):
        dissolved = _to_multipolygon_2d(unary_union(district_geoms_by_code[dcode]))
        district_rows.append(
            {
                "code": dcode,
                "name": dname,
                "level": "district",
                "parent_code": regency_code,
                "remark": "Dissolved from BATAS_ADMINISTRASI_AR (Ajudikasi 2015)",
                "geometry": dissolved,
            }
        )
    gdf_districts = gpd.GeoDataFrame(district_rows, crs="EPSG:4326")

    regency_geom = _to_multipolygon_2d(unary_union(list(gdf_districts.geometry)))
    gdf_regency = gpd.GeoDataFrame(
        [
            {
                "code": regency_code,
                "name": regency_name,
                "level": "regency",
                "parent_code": None,
                "remark": "Dissolved from BATAS_ADMINISTRASI_AR (Ajudikasi 2015)",
                "geometry": regency_geom,
            }
        ],
        crs="EPSG:4326",
    )

    if OUT_GPKG.exists():
        OUT_GPKG.unlink()
    gdf_regency.to_file(OUT_GPKG, layer="adm2_regency", driver="GPKG")
    gdf_districts.to_file(OUT_GPKG, layer="adm3_districts", driver="GPKG")
    gdf_villages.to_file(OUT_GPKG, layer="adm4_villages", driver="GPKG")

    now_iso = datetime.now(UTC).isoformat()
    manifest = {
        "schema_version": "1.0",
        "dataset_id": "D-01",
        "dataset_slug": "karawang-admin-boundaries-pemda",
        "region_code": "karawang",
        "prototype_source": False,
        "visibility": "internal",
        "data_origin": "reported",
        "valid_from": "2015-01-01",
        "source": {
            "provider": "Pemerintah Kabupaten Karawang / RTRW Peta Dasar (Ajudikasi 2015)",
            "dataset_title": "Batas Administrasi Kabupaten Karawang (Pemda / Ajudikasi 2015)",
            "description": (
                "Batas resmi kabupaten (1), kecamatan (30), dan desa/kelurahan (309) "
                "Kabupaten Karawang dari paket Peta Dasar RTRW (Ajudikasi 2015), dilengkapi "
                "pencocokan kode wilayah 1-ke-1."
            ),
            "source_type": "file_delivery",
            "source_reference": "D-01 · 01. Peta Dasar / BATAS_ADMINISTRASI_AR.shp (Ajudikasi 2015)",
            "original_source": "Pemkab Karawang — Peta Dasar RTRW (Ajudikasi 2015)",
            "license": "Internal Pemerintah Daerah Kabupaten Karawang",
        },
        "downloaded_at": now_iso,
        "qa_summary": {
            "regency_count": len(gdf_regency),
            "district_count": len(gdf_districts),
            "village_count": len(gdf_villages),
            "exact_name_code_matches": len(gdf_villages) - len(spatial_fallback_matches),
            "spatial_iou_code_matches": spatial_fallback_matches,
            "excluded_non_village_polygons": [
                {
                    "objectid": r["objectid"],
                    "kecamatan": r["kecamatan"],
                    "desa": r["desa"],
                    "action": "merged_into_district_and_regency_aoi_only",
                }
                for r in non_village_rows
            ],
            "total_area_km2": round(float(gdf_regency.to_crs("EPSG:32748").geometry.area.iloc[0] / 1e6), 2),
        },
        "artifacts": [
            {
                "filename": OUT_GPKG.name,
                "asset_type": "geopackage",
                "crs_epsg": 4326,
                "sha256": _sha256(OUT_GPKG),
                "size_bytes": OUT_GPKG.stat().st_size,
                "notes": "Layers: adm2_regency (1), adm3_districts (30), adm4_villages (309)",
            }
        ],
        "limitations": (
            "Kolom kode BPS/Kemendagri pada shapefile asal kosong (0/310) sehingga kode wilayah "
            "dipadankan 1-ke-1 dengan referensi wilayah Karawang (297 cocok nama langsung + 12 cocok "
            "spasial IoU dalam kecamatan). Satu poligon 'Area Tidak Terdefinisi' (OBJECTID 4936, "
            "Kec. Pangkalan) digabungkan ke batas kecamatan/kabupaten dan tidak dihitung sebagai desa."
        ),
    }
    OUT_MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"[OK] Prepared D-01: {len(gdf_regency)} regency, {len(gdf_districts)} districts, "
        f"{len(gdf_villages)} villages ({len(spatial_fallback_matches)} via spatial IoU), "
        f"excluded non-village={len(non_village_rows)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
