"""Unit tests for P4 deterministic E1/E2/E3 hotspot classifier, flags, and review state machine."""

from __future__ import annotations

import pytest

from app.modules.hotspots.classifier import (
    build_hotspot_explanation,
    classify_evidence_class,
    classify_land_context,
    derive_hotspot_flags,
    evaluate_event_hotspot_link_rule,
    has_physical_e3_support,
    validate_review_transition,
)


class TestEvidenceClassificationMatrix:
    """Verify all combinations of E1 (satellite), E2 (event), E3 (terrain), and analyst review."""

    def test_e1_plus_verified_precise_e2_is_confirmed(self) -> None:
        assert (
            classify_evidence_class(
                has_satellite_e1=True,
                has_verified_precise_e2=True,
                has_any_e2_report=True,
                has_physical_e3=True,
            )
            == "confirmed"
        )

    def test_e1_only_or_e1_plus_e3_is_satellite_indicated(self) -> None:
        assert (
            classify_evidence_class(
                has_satellite_e1=True,
                has_verified_precise_e2=False,
                has_physical_e3=False,
            )
            == "satellite_indicated"
        )
        assert (
            classify_evidence_class(
                has_satellite_e1=True,
                has_verified_precise_e2=False,
                has_physical_e3=True,
            )
            == "satellite_indicated"
        )

    def test_e1_plus_unverified_or_village_e2_stays_satellite_indicated(self) -> None:
        assert (
            classify_evidence_class(
                has_satellite_e1=True,
                has_verified_precise_e2=False,
                has_any_e2_report=True,
                has_physical_e3=True,
            )
            == "satellite_indicated"
        )

    def test_e2_without_e1_is_reported(self) -> None:
        assert (
            classify_evidence_class(
                has_satellite_e1=False,
                has_verified_precise_e2=False,
                has_any_e2_report=True,
                has_physical_e3=True,
            )
            == "reported"
        )

    def test_e3_only_is_topographic_potential(self) -> None:
        assert (
            classify_evidence_class(
                has_satellite_e1=False,
                has_verified_precise_e2=False,
                has_any_e2_report=False,
                has_physical_e3=True,
            )
            == "topographic_potential"
        )

    def test_analyst_confirmed_review_promotes_to_confirmed(self) -> None:
        assert (
            classify_evidence_class(
                has_satellite_e1=True,
                has_verified_precise_e2=False,
                review_status="confirmed",
            )
            == "confirmed"
        )


class TestLocationPrecisionEventLinkGuard:
    """Ensure coarse DIBI records (district/regency) never auto-confirm individual hotspots."""

    @pytest.mark.parametrize("precision", ["regency", "district"])
    def test_coarse_events_never_link_or_promote(self, precision: str) -> None:
        rule = evaluate_event_hotspot_link_rule(precision, "verified")
        assert rule.can_link_hotspot is False
        assert rule.can_promote_confirmed is False

    def test_village_event_links_as_context_only_without_auto_promotion(self) -> None:
        rule = evaluate_event_hotspot_link_rule("village", "verified")
        assert rule.can_link_hotspot is True
        assert rule.match_by_village is True
        assert rule.can_promote_confirmed is False

    @pytest.mark.parametrize(
        "precision,expected_buf", [("exact", 100.0), ("street", 100.0), ("approximate", 250.0)]
    )
    def test_precise_verified_events_promote_confirmed(
        self, precision: str, expected_buf: float
    ) -> None:
        rule = evaluate_event_hotspot_link_rule(precision, "verified")
        assert rule.can_link_hotspot is True
        assert rule.can_promote_confirmed is True
        assert rule.spatial_buffer_m == expected_buf

    def test_precise_unverified_event_links_without_promoting(self) -> None:
        rule = evaluate_event_hotspot_link_rule("exact", "unverified")
        assert rule.can_link_hotspot is True
        assert rule.can_promote_confirmed is False

    def test_rejected_event_never_links(self) -> None:
        rule = evaluate_event_hotspot_link_rule("exact", "rejected")
        assert rule.can_link_hotspot is False
        assert rule.can_promote_confirmed is False


class TestLandContextFlagsAndReviewStateMachine:
    def test_land_context_priority(self) -> None:
        assert classify_land_context(frac_settlement=0.25, frac_cropland=0.60) == "settlement"
        assert classify_land_context(frac_settlement=0.10, frac_aquaculture=0.35) == "aquaculture"
        assert classify_land_context(frac_settlement=0.05, frac_cropland=0.55) == "cropland"
        assert (
            classify_land_context(frac_settlement=0.20, frac_cropland=0.20, frac_other=0.60)
            == "mixed"
        )
        assert classify_land_context(frac_other=0.95) == "other"

    def test_industrial_roof_high_ground_and_urban_flags(self) -> None:
        flags = derive_hotspot_flags(
            observation_count=20,
            land_context="settlement",
            frac_settlement=0.95,
            hand_mean_m=18.5,
            distance_to_river_min_m=850.0,
            slope_mean_deg=1.2,
        )
        assert "urban_low_reliability" in flags
        assert "high_ground_check_roof_or_pond" in flags
        assert "few_observations" in flags

    def test_e3_support_thresholds(self) -> None:
        assert has_physical_e3_support(hand_mean_m=1.5) is True
        assert has_physical_e3_support(hand_mean_m=12.0, local_rel_elev_mean_m=-0.6) is True
        assert (
            has_physical_e3_support(
                hand_mean_m=6.0, distance_to_river_min_m=120.0, slope_mean_deg=1.5
            )
            is True
        )
        assert (
            has_physical_e3_support(
                hand_mean_m=15.0,
                local_rel_elev_mean_m=2.0,
                distance_to_river_min_m=900.0,
                slope_mean_deg=5.0,
            )
            is False
        )

    def test_review_state_machine_validation(self) -> None:
        validate_review_transition("unreviewed", "confirmed", "Diverifikasi survei BPBD")
        validate_review_transition("confirmed", "rejected", "Revisi setelah pengecekan lapangan")

        with pytest.raises(ValueError, match="minimal 5 karakter"):
            validate_review_transition("unreviewed", "confirmed", "ok")

        with pytest.raises(ValueError, match="sudah"):
            validate_review_transition("unreviewed", "unreviewed", "Tidak ada perubahan")

        with pytest.raises(ValueError, match="tidak diizinkan"):
            validate_review_transition("confirmed", "unreviewed", "Kembali ke awal tidak diizinkan")

    def test_explanation_includes_descriptive_non_probability_wording(self) -> None:
        text = build_hotspot_explanation(
            evidence_class="satellite_indicated",
            land_context="settlement",
            observation_count=200,
            detection_count=26,
            frequency_ratio=0.13,
            reported_event_count=0,
            hand_mean_m=1.2,
            slope_mean_deg=0.8,
            distance_to_river_min_m=150.0,
            flags=["urban_low_reliability"],
        )
        assert "26 dari 200 akuisisi" in text
        assert "bukan probabilitas banjir" in text
        assert "HAND rata-rata 1.2 m" in text
        assert "sensitivitas radar terbatas" in text


def test_mega_polygon_with_10_plus_buildings_rescued_to_mixed() -> None:
    # Vast rural floodplain polygon (99.9% cropland) inundating 30 houses -> rescued to 'mixed'
    assert (
        classify_land_context(
            frac_settlement=0.0009,
            frac_cropland=0.996,
            frac_aquaculture=0.0,
            frac_other=0.0032,
            exposed_buildings_count=30,
        )
        == "mixed"
    )
    # Single hut/shed (< 10 buildings) stays pure cropland
    assert (
        classify_land_context(
            frac_settlement=0.0,
            frac_cropland=0.99,
            exposed_buildings_count=2,
        )
        == "cropland"
    )
    # Coastal pond mega-polygon inundating >= 10 houses -> rescued to 'mixed'
    assert (
        classify_land_context(
            frac_settlement=0.01,
            frac_aquaculture=0.80,
            exposed_buildings_count=12,
        )
        == "mixed"
    )
