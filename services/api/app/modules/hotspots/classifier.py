"""Deterministic E1/E2/E3 hotspot evidence classification, flags, review transitions, and rationale.

References:
- PROTOTYPE_PLAN.md §6 P4 & §8
- DATABASE_DESIGN.md §3.4b
- docs/methodology/inundation-hotspots-v0.md
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

EvidenceClass = Literal[
    "confirmed",
    "satellite_indicated",
    "reported",
    "topographic_potential",
]
LandContext = Literal["settlement", "cropland", "aquaculture", "mixed", "other"]
ReviewStatus = Literal["unreviewed", "under_review", "confirmed", "rejected"]
LocationPrecision = Literal["exact", "approximate", "street", "village", "district", "regency"]
EventVerificationStatus = Literal["unverified", "under_review", "verified", "rejected"]

# State machine transitions allowed for human-in-the-loop hotspot reviews.
ALLOWED_REVIEW_TRANSITIONS: dict[str, frozenset[ReviewStatus]] = {
    "unreviewed": frozenset({"under_review", "confirmed", "rejected"}),
    "under_review": frozenset({"confirmed", "rejected", "unreviewed"}),
    "confirmed": frozenset({"under_review", "rejected"}),
    "rejected": frozenset({"under_review", "confirmed"}),
}

LAND_CONTEXT_LABELS_ID: dict[str, str] = {
    "settlement": "Permukiman / Terbangun",
    "cropland": "Sawah / Lahan Pertanian",
    "aquaculture": "Tambak / Pesisir",
    "mixed": "Campuran",
    "other": "Tutupan Lahan Lain",
}

EVIDENCE_CLASS_LABELS_ID: dict[str, str] = {
    "confirmed": "Terkonfirmasi (E1 + E2 / Verifikasi Analis)",
    "satellite_indicated": "Terindikasi Satelit (E1, Belum Terverifikasi)",
    "reported": "Dilaporkan (E2)",
    "topographic_potential": "Potensi Topografis (E3 saja)",
}


@dataclass(frozen=True)
class EventHotspotLinkRule:
    """Policy deciding how a flood_event may link to hotspots based on location precision."""

    can_link_hotspot: bool
    can_promote_confirmed: bool
    spatial_buffer_m: float | None
    match_by_village: bool
    note: str


def evaluate_event_hotspot_link_rule(
    location_precision: str,
    verification_status: str,
) -> EventHotspotLinkRule:
    """Enforce strict location-precision truthfulness for E2 -> hotspot linkage.

    Coarse `regency` / `district` records (such as BNPB DIBI summaries) MUST NOT link to
    individual hotspots or auto-promote them to `confirmed`.
    """
    if verification_status == "rejected":
        return EventHotspotLinkRule(
            can_link_hotspot=False,
            can_promote_confirmed=False,
            spatial_buffer_m=None,
            match_by_village=False,
            note="Kejadian berstatus ditolak; tidak ditautkan ke titik rawan.",
        )

    is_verified = verification_status == "verified"

    if location_precision in {"exact", "street"}:
        return EventHotspotLinkRule(
            can_link_hotspot=True,
            can_promote_confirmed=is_verified,
            spatial_buffer_m=100.0,
            match_by_village=False,
            note=(
                "Tautan spasial presisi titik/jalan (buffer <= 100 m EPSG:32748); "
                + (
                    "meningkatkan bukti ke Terkonfirmasi (E1+E2)."
                    if is_verified
                    else "menunggu verifikasi kejadian sebelum menaikkan status ke Terkonfirmasi."
                )
            ),
        )

    if location_precision == "approximate":
        return EventHotspotLinkRule(
            can_link_hotspot=True,
            can_promote_confirmed=is_verified,
            spatial_buffer_m=250.0,
            match_by_village=False,
            note=(
                "Tautan spasial perkiraan lokasi (buffer <= 250 m EPSG:32748); "
                + (
                    "meningkatkan bukti ke Terkonfirmasi (E1+E2)."
                    if is_verified
                    else "dicatat sebagai konteks hingga kejadian terverifikasi."
                )
            ),
        )

    if location_precision == "village":
        return EventHotspotLinkRule(
            can_link_hotspot=True,
            can_promote_confirmed=False,
            spatial_buffer_m=None,
            match_by_village=True,
            note=(
                "Kejadian tingkat desa ditautkan sebagai konteks E2 desa; "
                "tidak otomatis menaikkan seluruh poligon desa menjadi Terkonfirmasi "
                "tanpa verifikasi lokasi spesifik oleh analis."
            ),
        )

    # district or regency
    return EventHotspotLinkRule(
        can_link_hotspot=False,
        can_promote_confirmed=False,
        spatial_buffer_m=None,
        match_by_village=False,
        note=(
            f"Presisi lokasi '{location_precision}' terlalu kasar untuk ditautkan ke poligon "
            "titik rawan individual; hanya direkam pada cakupan wilayah administrasi."
        ),
    )


def classify_land_context(
    *,
    frac_settlement: float = 0.0,
    frac_cropland: float = 0.0,
    frac_aquaculture: float = 0.0,
    frac_other: float = 0.0,
    exposed_buildings_count: int = 0,
) -> LandContext:
    """Classify dominant land context while prioritizing settlement exposure visibility.

    Large contiguous floodplain polygons (e.g. paddy plain touching a village edge) may
    have low settlement area ratio (< 0.25) despite physically inundating >= 10 buildings;
    those are rescued into 'mixed' so residential exposure is never hidden as pure cropland.
    """
    fs = max(0.0, float(frac_settlement or 0.0))
    fc = max(0.0, float(frac_cropland or 0.0))
    fa = max(0.0, float(frac_aquaculture or 0.0))
    fo = max(0.0, float(frac_other or 0.0))
    bldgs = max(0, int(exposed_buildings_count or 0))

    if fs >= 0.25:
        return "settlement"
    if bldgs >= 10 and (fa >= 0.30 or fc >= 0.50):
        return "mixed"
    if fa >= 0.30:
        return "aquaculture"
    if fc >= 0.50:
        return "cropland"

    active_classes = sum(1 for val in (fs, fc, fa, fo) if val >= 0.15)
    if active_classes >= 2:
        return "mixed"
    return "other"


def has_physical_e3_support(
    *,
    hand_mean_m: float | None,
    slope_mean_deg: float | None = None,
    local_rel_elev_mean_m: float | None = None,
    distance_to_river_min_m: float | None = None,
) -> bool:
    """Return True when physical terrain indicators support surface water accumulation (E3)."""
    if hand_mean_m is not None and hand_mean_m <= 3.0:
        return True
    if local_rel_elev_mean_m is not None and local_rel_elev_mean_m <= -0.3:
        return True
    return (
        distance_to_river_min_m is not None
        and distance_to_river_min_m <= 250.0
        and (slope_mean_deg is None or slope_mean_deg <= 3.0)
    )


def classify_evidence_class(
    *,
    has_satellite_e1: bool,
    has_verified_precise_e2: bool,
    has_any_e2_report: bool = False,
    has_physical_e3: bool = False,
    review_status: str = "unreviewed",
) -> EvidenceClass:
    """Determine canonical evidence class (E1/E2/E3) without overstating certainty."""
    if review_status == "confirmed":
        return "confirmed"
    if has_satellite_e1 and has_verified_precise_e2:
        return "confirmed"
    if has_satellite_e1:
        return "satellite_indicated"
    if has_verified_precise_e2 or has_any_e2_report:
        return "reported"
    if has_physical_e3:
        return "topographic_potential"
    return "topographic_potential"


def derive_hotspot_flags(
    *,
    observation_count: int | None,
    land_context: str,
    frac_settlement: float = 0.0,
    frac_cropland: float = 0.0,
    frac_aquaculture: float = 0.0,
    hand_mean_m: float | None = None,
    distance_to_river_min_m: float | None = None,
    slope_mean_deg: float | None = None,
) -> list[str]:
    """Produce transparent diagnostic flags alerting analysts to known SAR confounders."""
    flags: list[str] = []
    if land_context == "cropland" or frac_cropland >= 0.35:
        flags.append("cropland_seasonal_flooding_possible")
    if land_context == "aquaculture" or frac_aquaculture >= 0.20:
        flags.append("aquaculture_coastal_confounder")
    if frac_settlement >= 0.70:
        flags.append("urban_low_reliability")
    if (
        hand_mean_m is not None
        and hand_mean_m > 10.0
        and (distance_to_river_min_m is None or distance_to_river_min_m > 500.0)
    ):
        flags.append("high_ground_check_roof_or_pond")
    if observation_count is not None and observation_count < 30:
        flags.append("few_observations")
    if slope_mean_deg is not None and slope_mean_deg > 8.0:
        flags.append("steep_slope_anomaly")
    return flags


def validate_review_transition(from_status: str, to_status: str, reason: str) -> None:
    """Validate review status transition and mandatory analyst reason."""
    cleaned_reason = reason.strip()
    if len(cleaned_reason) < 5:
        raise ValueError("Alasan review wajib diisi (minimal 5 karakter).")
    if from_status == to_status:
        raise ValueError(f"Status review sudah '{to_status}'; pilih status baru yang berbeda.")
    allowed = ALLOWED_REVIEW_TRANSITIONS.get(from_status)
    if allowed is None or to_status not in allowed:
        raise ValueError(
            f"Transisi status review dari '{from_status}' ke '{to_status}' tidak diizinkan."
        )


def build_hotspot_explanation(
    *,
    evidence_class: str,
    land_context: str,
    observation_count: int | None,
    detection_count: int | None,
    frequency_ratio: float | None,
    reported_event_count: int,
    hand_mean_m: float | None,
    slope_mean_deg: float | None,
    distance_to_river_min_m: float | None,
    flags: list[str],
    review_status: str = "unreviewed",
    in_river_sempadan: bool | None = None,
    river_sempadan_overlap_pct: float | None = None,
    dem_source: str | None = None,
) -> str:
    """Generate a plain-Indonesian, transparent rationale for a hotspot classification."""
    parts: list[str] = []

    class_label = EVIDENCE_CLASS_LABELS_ID.get(evidence_class, evidence_class)
    land_label = LAND_CONTEXT_LABELS_ID.get(land_context, land_context)
    parts.append(f"Klasifikasi {class_label} pada konteks lahan {land_label}.")

    if observation_count and detection_count is not None:
        pct = (
            frequency_ratio * 100.0
            if frequency_ratio is not None
            else (detection_count / max(observation_count, 1)) * 100.0
        )
        parts.append(
            f"Bukti E1 (Sentinel-1): terdeteksi pada {detection_count} dari {observation_count} "
            f"akuisisi valid (rasio frekuensi deskriptif {pct:.1f}%, bukan probabilitas banjir)."
        )

    if reported_event_count > 0:
        parts.append(
            f"Bukti E2 (Laporan): terdapat {reported_event_count} catatan kejadian banjir tertaut."
        )
    elif review_status == "confirmed":
        parts.append("Status dikonfirmasi oleh analis melalui proses review ber-audit.")
    else:
        parts.append(
            "Bukti E2 (Laporan): belum ada laporan kejadian presisi terverifikasi tertaut."
        )

    e3_bits: list[str] = []
    if hand_mean_m is not None:
        e3_bits.append(f"HAND rata-rata {hand_mean_m:.1f} m")
    if slope_mean_deg is not None:
        e3_bits.append(f"lereng {slope_mean_deg:.1f}°")
    if in_river_sempadan is True:
        if river_sempadan_overlap_pct is not None:
            e3_bits.append(
                f"berada dalam Sempadan Sungai RTRW 2025 (K09B, tumpang-tindih "
                f"{river_sempadan_overlap_pct:.1f}%)"
            )
        else:
            e3_bits.append("berada dalam Sempadan Sungai RTRW 2025 (K09B)")
    elif in_river_sempadan is False:
        e3_bits.append("di luar kawasan Sempadan Sungai RTRW 2025 (K09B)")
    elif distance_to_river_min_m is not None:
        e3_bits.append(f"jarak minimum ke sungai/saluran {distance_to_river_min_m:.0f} m")

    if e3_bits:
        dem_tag = (
            " (DEMNAS BIG 8 m)"
            if isinstance(dem_source, str) and "demnas" in dem_source.lower()
            else ""
        )
        parts.append(f"Indikator fisik E3{dem_tag}: {', '.join(e3_bits)}.")

    cautions: list[str] = []
    if "cropland_seasonal_flooding_possible" in flags:
        cautions.append("didominasi sawah/irigasi musiman")
    if "aquaculture_coastal_confounder" in flags:
        cautions.append("berdekatan dengan tambak/perairan pesisir")
    if "urban_low_reliability" in flags:
        cautions.append("kawasan terbangun padat (sensitivitas radar terbatas)")
    if "high_ground_check_roof_or_pond" in flags:
        cautions.append(
            "HAND > 10 m dan jauh dari sungai, perlu cek potensi pantulan atap datar/kolam"
        )
    if cautions:
        parts.append(f"Catatan kehati-hatian: {'; '.join(cautions)}.")

    return " ".join(parts)
