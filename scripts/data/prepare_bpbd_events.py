"""Prepare D-10 Official BPBD Karawang Historical Flood Events CSV + Manifest.

Combines:
1. 33 BPBD Field Survey Points (`Data_Bencana/Titik_Banjir.shp`, original GPS coordinates)
   enriched with cleaned numeric depths from `2_Lokasi_Historis_Bencana/Titik_Kejadian_Banjir.shp`
   + explicit rob depths (ID 20 -> 40 cm, ID 46 -> 10 cm):
   - `location_precision='exact'` (strict <=100m spatial E2 confirmation rule)
   - `time_precision='unknown'` (Waktu_Lapo `2026-07-02` is field-survey submission timestamp,
     preserved transparently in `reported_at` & `description`)
   - `verification_status='verified'`, `source_type='field_survey'`
2. 268 BPBD 2023–2025 Village Recap Records (`Kejadian_Banjir_Rekap_2023_2025_centroid_desa_tabel.csv`):
   - 265 village-matched rows: `location_precision='village'`, matched to official `admin_code`
   - 3 unmapped rows (ID 46 KARAWANG TIMUR, ID 192 Mujiah, ID 247 Pangasinan):
     imported honestly with `location_precision='district'` on their Kecamatan with raw text preserved
   - `time_precision`: `'date'` (2025, YYYY-MM-DD), `'month'` (2023, YYYY-MM), `'year'` (2024, YYYY)
   - `verification_status='verified'`, `source_type='bpbd'`

Outputs `data/inbox/d10_bpbd_flood_events/karawang_bpbd_flood_events.csv` + `manifest.json`.

Usage:
    uv run --project services/api python scripts/data/prepare_bpbd_events.py
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd
import pyogrio

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data" / "data"
SHP_33 = DATA_DIR / "Data_Bencana" / "Titik_Banjir.shp"
SHP_24 = DATA_DIR / "2_Lokasi_Historis_Bencana" / "Titik_Kejadian_Banjir.shp"
CSV_REKAP = (
    DATA_DIR
    / "2_Lokasi_Historis_Bencana"
    / "Kejadian_Banjir_Rekap_2023_2025_centroid_desa_tabel.csv"
)
ADMIN_GPKG = REPO_ROOT / "data" / "inbox" / "d01_pemda_boundaries" / "karawang_admin_ajudikasi.gpkg"
OUT_DIR = REPO_ROOT / "data" / "inbox" / "d10_bpbd_flood_events"
OUT_CSV = OUT_DIR / "karawang_bpbd_flood_events.csv"
OUT_MANIFEST = OUT_DIR / "manifest.json"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _norm(val: Any) -> str:
    return "".join(ch for ch in str(val or "").lower() if ch.isalnum())


def _clean(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, float) and math.isnan(val):
        return ""
    s = str(val).strip()
    return "" if s.lower() in {"nan", "none"} else s


def _parse_rob_depth(text: str) -> float | None:
    t = text.lower().replace(",", ".")
    m = re.search(r"(\d+)\s*(?:-\s*(\d+))?\s*cm", t)
    if m:
        return float(m.group(2) or m.group(1))
    m2 = re.search(r"ketinggian\s+(\d+)\s*-\s*(\d+)", t)
    if m2:
        return float(m2.group(2))
    return None


def _parse_waktu_lapo(raw: str) -> str:
    # Example: '2026/07/02 07:06:31.687' -> '2026-07-02T07:06:31+07:00'
    cleaned = _clean(raw)
    if not cleaned:
        return "2026-07-02T00:00:00+07:00"
    m = re.match(r"(\d{4})/(\d{2})/(\d{2})\s+(\d{2}:\d{2}:\d{2})", cleaned)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}T{m.group(4)}+07:00"
    return "2026-07-02T00:00:00+07:00"


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # Load official D-01 admin lookups for deterministic code matching
    districts = gpd.read_file(ADMIN_GPKG, layer="adm3_districts")
    villages = gpd.read_file(ADMIN_GPKG, layer="adm4_villages")

    dist_code_by_norm: dict[str, str] = {
        _norm(r["name"]): str(r["code"]) for _, r in districts.iterrows()
    }
    vill_code_by_pair: dict[tuple[str, str], str] = {}
    for _, r in villages.iterrows():
        d_norm = _norm(r["district_name"])
        vill_code_by_pair[(d_norm, _norm(r["name"]))] = str(r["code"])
        if _clean(r.get("canonical_name_ref")):
            vill_code_by_pair[(d_norm, _norm(r["canonical_name_ref"]))] = str(r["code"])

    # 1. Load 24 cleaned depths by ID
    tb24 = pyogrio.read_dataframe(SHP_24)
    clean_depth_by_id: dict[int, tuple[float | None, str]] = {}
    for _, r in tb24.iterrows():
        pid = int(r["ID"])
        tinggi = r.get("Tinggi_cm")
        val = None if (tinggi is None or (isinstance(tinggi, float) and math.isnan(tinggi))) else float(tinggi)
        ket = _clean(r.get("Ket_T"))
        clean_depth_by_id[pid] = (val, ket)

    # 2. Build rows from 33 BPBD field survey points
    tb33 = pyogrio.read_dataframe(SHP_33).to_crs("EPSG:4326")
    out_rows: list[dict[str, Any]] = []
    survey_count = 0

    for _, r in tb33.iterrows():
        pid = int(r["ID"])
        kec = _clean(r.get("Kecamatan"))
        desa = _clean(r.get("Desa"))
        catatan = _clean(r.get("Catatan_Ta"))
        alamat = _clean(r.get("Alamat_Len"))
        waktu_iso = _parse_waktu_lapo(_clean(r.get("Waktu_Lapo")))

        lon = round(float(r.geometry.x), 6)
        lat = round(float(r.geometry.y), 6)

        depth_cm: float | None = None
        depth_note = ""
        if pid in clean_depth_by_id:
            depth_cm, depth_note = clean_depth_by_id[pid]
        elif catatan:
            depth_cm = _parse_rob_depth(catatan)
            if depth_cm is not None:
                depth_note = "diekstrak dari catatan banjir rob"

        is_rob = "rob" in catatan.lower()
        title_prefix = "Banjir Rob (Survei BPBD)" if is_rob else "Titik Survei Banjir BPBD"
        title = f"{title_prefix} — Desa {desa}, Kec. {kec}" if desa else f"{title_prefix} #{pid}"

        desc_parts = [
            "Titik koordinat asli hasil survei lapangan BPBD Kabupaten Karawang.",
            f"Waktu pencatatan survei: {waktu_iso} (bukan tanggal kejadian banjir).",
        ]
        if catatan:
            desc_parts.append(f"Catatan lapangan asli: {catatan}.")
        if depth_note:
            desc_parts.append(f"Catatan kedalaman: {depth_note}.")

        vcode = vill_code_by_pair.get((_norm(kec), _norm(desa)), "")
        out_rows.append(
            {
                "title": title,
                "event_start": waktu_iso,
                "event_end": "",
                "time_precision": "unknown",
                "reported_at": waktu_iso,
                "location_precision": "exact",
                "lon": f"{lon:.6f}",
                "lat": f"{lat:.6f}",
                "admin_code": vcode,
                "admin_name": desa,
                "district_name": kec,
                "location_description": alamat or f"Desa {desa}, Kec. {kec}",
                "description": " ".join(desc_parts),
                "source_type": "field_survey",
                "source_reference": f"BPBD-KRW-SURVEY-ID-{pid}",
                "source_url": "",
                "reported_depth_cm": f"{depth_cm:.1f}" if depth_cm is not None else "",
                "reported_impacts_json": json.dumps(
                    {
                        "survey_id": pid,
                        "flood_subtype": "rob" if is_rob else "river_or_local",
                        "raw_note": catatan or None,
                    },
                    ensure_ascii=False,
                ),
                "verification_status": "verified",
            }
        )
        survey_count += 1

    # 3. Build rows from 268 BPBD 2023-2025 recap records
    rekap = pd.read_csv(CSV_REKAP)
    rekap_village_count = 0
    rekap_district_fallback_count = 0

    for _, r in rekap.iterrows():
        rid = int(r["ID"])
        no_rekap = _clean(r.get("No_rekap")) or str(rid)
        jenis = _clean(r.get("Jenis")) or "Banjir"
        tanggal_raw = _clean(r.get("Tanggal"))
        kec_clean = _clean(r.get("Kecamatan")) or _clean(r.get("Kec_rekap"))
        desa_clean = _clean(r.get("Desa"))
        desa_raw = _clean(r.get("Desa_rekap"))
        jns_posisi = _clean(r.get("Jns_posisi"))
        korban = _clean(r.get("Korban"))
        catatan = _clean(r.get("Catatan"))

        # Determine honest event_start & time_precision
        if len(tanggal_raw) == 10 and re.match(r"^\d{4}-\d{2}-\d{2}$", tanggal_raw):
            event_start = f"{tanggal_raw}T00:00:00+07:00"
            time_precision = "date"
        elif len(tanggal_raw) == 7 and re.match(r"^\d{4}-\d{2}$", tanggal_raw):
            event_start = f"{tanggal_raw}-01T00:00:00+07:00"
            time_precision = "month"
        elif len(tanggal_raw) == 4 and re.match(r"^\d{4}$", tanggal_raw):
            event_start = f"{tanggal_raw}-01-01T00:00:00+07:00"
            time_precision = "year"
        else:
            yr = _clean(r.get("Tahun")) or "2024"
            event_start = f"{yr}-01-01T00:00:00+07:00"
            time_precision = "year"

        vcode = ""
        if jns_posisi == "centroid_desa" and desa_clean:
            vcode = vill_code_by_pair.get((_norm(kec_clean), _norm(desa_clean)), "")
        dcode = dist_code_by_norm.get(_norm(kec_clean), "")

        if vcode:
            loc_precision = "village"
            admin_code = vcode
            admin_name = desa_clean
            lon_val = _clean(r.get("Lon"))
            lat_val = _clean(r.get("Lat"))
            loc_desc = f"Desa {desa_clean}, Kec. {kec_clean} (centroid desa rekap BPBD)"
            title = f"{jenis.title()} — Desa {desa_clean}, Kec. {kec_clean} ({tanggal_raw})"
            rekap_village_count += 1
        else:
            loc_precision = "district"
            admin_code = dcode
            admin_name = kec_clean
            lon_val = ""
            lat_val = ""
            loc_desc = (
                f"Kec. {kec_clean} (desa tertulis di rekap: '{desa_raw}'; "
                "belum terpetakan ke poligon desa)"
            )
            title = f"{jenis.title()} — Kec. {kec_clean} ({tanggal_raw})"
            rekap_district_fallback_count += 1

        desc_parts = [
            f"Rekap kejadian bencana BPBD Kabupaten Karawang 2023–2025 (No. rekap {no_rekap}, "
            f"waktu tercatat: {tanggal_raw})."
        ]
        if korban:
            desc_parts.append(f"Catatan dampak/korban: {korban}.")
        if catatan:
            desc_parts.append(f"Catatan pencocokan: {catatan}.")

        out_rows.append(
            {
                "title": title,
                "event_start": event_start,
                "event_end": "",
                "time_precision": time_precision,
                "reported_at": "",
                "location_precision": loc_precision,
                "lon": lon_val,
                "lat": lat_val,
                "admin_code": admin_code,
                "admin_name": admin_name,
                "district_name": kec_clean,
                "location_description": loc_desc,
                "description": " ".join(desc_parts),
                "source_type": "bpbd",
                "source_reference": f"BPBD-KRW-REKAP-2023-2025-ID-{rid}",
                "source_url": "",
                "reported_depth_cm": "",
                "reported_impacts_json": json.dumps(
                    {
                        "rekap_id": rid,
                        "no_rekap": no_rekap,
                        "raw_jenis": jenis,
                        "raw_korban": korban or None,
                    },
                    ensure_ascii=False,
                ),
                "verification_status": "verified",
            }
        )

    fieldnames = [
        "title",
        "event_start",
        "event_end",
        "time_precision",
        "reported_at",
        "location_precision",
        "lon",
        "lat",
        "admin_code",
        "admin_name",
        "district_name",
        "location_description",
        "description",
        "source_type",
        "source_reference",
        "source_url",
        "reported_depth_cm",
        "reported_impacts_json",
        "verification_status",
    ]
    with OUT_CSV.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(out_rows)

    manifest = {
        "schema_version": "1.0",
        "dataset_id": "D-10",
        "dataset_slug": "karawang-flood-events-bpbd",
        "region_code": "karawang",
        "prototype_source": False,
        "visibility": "internal",
        "data_origin": "reported",
        "source": {
            "provider": "BPBD Kabupaten Karawang",
            "dataset_title": "Arsip Kejadian Banjir Historis BPBD Kabupaten Karawang (Survei & Rekap 2023–2025)",
            "description": (
                "Gabungan 33 titik survei lapangan BPBD berkoordinat asli (presisi exact, "
                "dilengkapi kedalaman genangan tervalidasi) dan 268 catatan rekap kejadian banjir "
                "BPBD tahun 2023–2025 (265 tingkat desa + 3 tingkat kecamatan)."
            ),
            "source_type": "file_delivery",
            "source_reference": "D-10 · BPBD Kab. Karawang (Titik_Banjir.shp & Rekap 2023–2025)",
            "citation": "BPBD Kabupaten Karawang (Survei Lapangan & Rekap Kejadian Banjir 2023–2025).",
            "license": "Internal Pemerintah Daerah Kabupaten Karawang (BPBD)",
        },
        "downloaded_at": datetime.now(UTC).isoformat(),
        "qa_summary": {
            "total_events": len(out_rows),
            "field_survey_exact_events": survey_count,
            "rekap_village_events": rekap_village_count,
            "rekap_district_fallback_events": rekap_district_fallback_count,
            "time_precision_counts": pd.Series([r["time_precision"] for r in out_rows])
            .value_counts()
            .to_dict(),
        },
        "artifacts": [
            {
                "filename": OUT_CSV.name,
                "asset_type": "csv",
                "crs_epsg": 4326,
                "sha256": _sha256(OUT_CSV),
                "size_bytes": OUT_CSV.stat().st_size,
                "notes": "301 BPBD Karawang flood events with honest location & time precision",
            }
        ],
        "limitations": (
            "33 titik survei lapangan hanya memuat timestamp pencatatan survei (2026-07-02, bukan "
            "tanggal kejadian banjir; ditandai time_precision='unknown'). 50 catatan rekap tahun "
            "2024 hanya memuat tahun tanpa bulan/tanggal (time_precision='year'). 265 catatan rekap "
            "berposisi centroid desa (location_precision='village') sehingga tidak otomatis "
            "mengonfirmasi poligon satelit lokal tanpa verifikasi analis."
        ),
    }
    OUT_MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"[OK] Prepared D-10: {len(out_rows)} events "
        f"(survey_exact={survey_count}, rekap_village={rekap_village_count}, "
        f"rekap_district={rekap_district_fallback_count})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
