"""P4 schema: rainfall_observations, flood_events, inundation_hotspots, exposure, MVT index.

Revision ID: 0003_p4_hotspots_exposure
Revises: 0002_p2_core_schema
Create Date: 2026-12-17 02:30:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0003_p4_hotspots_exposure"
down_revision: str | Sequence[str] | None = "0002_p2_core_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_MUTABLE_P4_TABLES: tuple[str, ...] = (
    "flood_events",
    "inundation_hotspots",
    "exposure_results",
)


def upgrade() -> None:
    # ------------------------------------------------------------------
    # 1. Extend processing_jobs job_type enum & buildings thematic index
    # ------------------------------------------------------------------
    op.execute(
        """
        ALTER TABLE public.processing_jobs
            DROP CONSTRAINT IF EXISTS ck_processing_jobs_job_type_valid;
        ALTER TABLE public.processing_jobs
            ADD CONSTRAINT ck_processing_jobs_job_type_valid CHECK (
                job_type IN (
                    'vector_import', 'external_import', 'dem_ingest',
                    'terrain_derivatives', 'rainfall_ingest', 's1_scene_catalog',
                    's1_scene_export', 's1_flood_detection', 'hotspot_import',
                    'event_import', 'exposure_analysis', 'risk_assessment',
                    'quality_check', 'freshness_check'
                )
            );
        """
    )

    op.execute(
        """
        ALTER TABLE public.buildings
            ADD COLUMN IF NOT EXISTS in_active_hotspot BOOLEAN NOT NULL DEFAULT false;
        CREATE INDEX IF NOT EXISTS ix_buildings_geom_3857
            ON public.buildings USING gist (ST_Transform(geom, 3857));
        CREATE INDEX IF NOT EXISTS ix_buildings_in_active_hotspot
            ON public.buildings (region_id, in_active_hotspot)
            WHERE in_active_hotspot = true;
        """
    )

    # ------------------------------------------------------------------
    # 2. rainfall_observations (DATABASE_DESIGN §3.4)
    # ------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE public.rainfall_observations (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            dataset_id UUID NOT NULL REFERENCES public.datasets(id) ON DELETE RESTRICT,
            asset_id UUID REFERENCES public.data_assets(id) ON DELETE SET NULL,
            observation_kind TEXT NOT NULL,
            station_id UUID,
            admin_area_id UUID REFERENCES public.administrative_areas(id) ON DELETE CASCADE,
            hydrological_unit_id UUID REFERENCES public.hydrological_units(id) ON DELETE CASCADE,
            period_start TIMESTAMPTZ NOT NULL,
            period_end TIMESTAMPTZ NOT NULL,
            aggregation TEXT NOT NULL,
            aggregation_tz TEXT NOT NULL DEFAULT 'UTC',
            statistic TEXT NOT NULL,
            value_mm DOUBLE PRECISION NOT NULL,
            valid_pixel_ratio REAL,
            data_origin TEXT NOT NULL,
            quality_flag TEXT NOT NULL DEFAULT 'ok',
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_rainfall_observations_kind_valid CHECK (
                observation_kind IN ('station', 'grid_zonal')
            ),
            CONSTRAINT ck_rainfall_observations_aggregation_valid CHECK (
                aggregation IN ('30min', 'hourly', 'daily')
            ),
            CONSTRAINT ck_rainfall_observations_statistic_valid CHECK (
                statistic IN ('value', 'mean', 'max', 'min')
            ),
            CONSTRAINT ck_rainfall_observations_value_nonneg CHECK (
                value_mm >= 0
            ),
            CONSTRAINT ck_rainfall_observations_period_order CHECK (
                period_end >= period_start
            ),
            CONSTRAINT ck_rainfall_observations_data_origin_valid CHECK (
                data_origin IN ('observed', 'satellite_estimate')
            ),
            CONSTRAINT ck_rainfall_observations_quality_flag_valid CHECK (
                quality_flag IN ('ok', 'suspect', 'missing_filled', 'provisional')
            ),
            CONSTRAINT ck_rainfall_observations_target_consistency CHECK (
                (
                    observation_kind = 'station'
                    AND station_id IS NOT NULL
                    AND admin_area_id IS NULL
                    AND hydrological_unit_id IS NULL
                ) OR (
                    observation_kind = 'grid_zonal'
                    AND station_id IS NULL
                    AND (
                        (admin_area_id IS NOT NULL AND hydrological_unit_id IS NULL)
                        OR (admin_area_id IS NULL AND hydrological_unit_id IS NOT NULL)
                    )
                )
            )
        );
        CREATE UNIQUE INDEX uq_rainfall_observations_dedupe
            ON public.rainfall_observations (
                dataset_id,
                observation_kind,
                COALESCE(station_id, admin_area_id, hydrological_unit_id),
                period_start,
                aggregation,
                statistic
            );
        CREATE INDEX ix_rainfall_observations_period_start_brin
            ON public.rainfall_observations USING brin (period_start);
        CREATE INDEX ix_rainfall_observations_admin_period
            ON public.rainfall_observations (admin_area_id, period_start)
            WHERE admin_area_id IS NOT NULL;
        CREATE INDEX ix_rainfall_observations_hydro_period
            ON public.rainfall_observations (hydrological_unit_id, period_start)
            WHERE hydrological_unit_id IS NOT NULL;
        """
    )

    # ------------------------------------------------------------------
    # 3. flood_events & flood_event_areas (DATABASE_DESIGN §3.4 subset)
    # ------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE public.flood_events (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            region_id UUID NOT NULL REFERENCES public.regions(id),
            title TEXT NOT NULL,
            event_start TIMESTAMPTZ NOT NULL,
            event_end TIMESTAMPTZ,
            time_precision TEXT NOT NULL DEFAULT 'date',
            geom geometry(Geometry, 4326) NOT NULL,
            location_precision TEXT NOT NULL,
            location_description TEXT,
            description TEXT,
            source_type TEXT NOT NULL,
            source_reference TEXT NOT NULL,
            source_url TEXT,
            reported_at TIMESTAMPTZ,
            reported_depth_cm REAL,
            reported_impacts JSONB NOT NULL DEFAULT '{}'::jsonb,
            verification_status TEXT NOT NULL DEFAULT 'unverified',
            verified_by UUID REFERENCES public.users(id),
            verified_at TIMESTAMPTZ,
            verification_note TEXT,
            data_origin TEXT NOT NULL DEFAULT 'reported',
            import_asset_id UUID REFERENCES public.data_assets(id) ON DELETE SET NULL,
            is_demo BOOLEAN NOT NULL DEFAULT false,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            created_by UUID REFERENCES public.users(id),
            CONSTRAINT ck_flood_events_period_order CHECK (
                event_end IS NULL OR event_end >= event_start
            ),
            CONSTRAINT ck_flood_events_time_precision_valid CHECK (
                time_precision IN ('exact', 'date', 'month')
            ),
            CONSTRAINT ck_flood_events_geom_valid CHECK (
                ST_IsValid(geom) AND GeometryType(geom) IN (
                    'POINT', 'MULTIPOINT', 'LINESTRING', 'MULTILINESTRING',
                    'POLYGON', 'MULTIPOLYGON'
                )
            ),
            CONSTRAINT ck_flood_events_location_precision_valid CHECK (
                location_precision IN (
                    'exact', 'approximate', 'street', 'village', 'district', 'regency'
                )
            ),
            CONSTRAINT ck_flood_events_source_type_valid CHECK (
                source_type IN (
                    'bpbd', 'bnpb', 'pemda', 'field_survey',
                    'news_media', 'community', 'other'
                )
            ),
            CONSTRAINT ck_flood_events_reported_depth_nonneg CHECK (
                reported_depth_cm IS NULL OR reported_depth_cm >= 0
            ),
            CONSTRAINT ck_flood_events_verification_status_valid CHECK (
                verification_status IN ('unverified', 'under_review', 'verified', 'rejected')
            ),
            CONSTRAINT ck_flood_events_data_origin_valid CHECK (
                data_origin IN ('reported', 'observed', 'demo')
            ),
            CONSTRAINT ck_flood_events_is_demo_matches_origin CHECK (
                is_demo = (data_origin = 'demo')
            )
        );
        CREATE INDEX ix_flood_events_geom ON public.flood_events USING gist (geom);
        CREATE INDEX ix_flood_events_region_start
            ON public.flood_events (region_id, event_start DESC);
        """
    )

    op.execute(
        """
        CREATE TABLE public.flood_event_areas (
            flood_event_id UUID NOT NULL REFERENCES public.flood_events(id) ON DELETE CASCADE,
            admin_area_id UUID NOT NULL
                REFERENCES public.administrative_areas(id) ON DELETE CASCADE,
            relation TEXT NOT NULL DEFAULT 'intersects',
            CONSTRAINT pk_flood_event_areas PRIMARY KEY (flood_event_id, admin_area_id),
            CONSTRAINT ck_flood_event_areas_relation_valid CHECK (
                relation IN ('intersects', 'reported')
            )
        );
        CREATE INDEX ix_flood_event_areas_admin_area_id
            ON public.flood_event_areas (admin_area_id);
        """
    )

    # ------------------------------------------------------------------
    # 4. Inundation Hotspots & Append-Only Reviews (DATABASE_DESIGN §3.4b)
    # ------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE public.inundation_hotspots (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            region_id UUID NOT NULL REFERENCES public.regions(id),
            analysis_run_id UUID NOT NULL REFERENCES public.analysis_runs(id) ON DELETE RESTRICT,
            hotspot_code TEXT NOT NULL,
            geom geometry(MultiPolygon, 4326) NOT NULL,
            centroid geometry(Point, 4326) NOT NULL,
            area_m2 DOUBLE PRECISION NOT NULL,
            evidence_class TEXT NOT NULL,
            observation_count INTEGER,
            detection_count INTEGER,
            frequency_ratio REAL,
            first_detected_at TIMESTAMPTZ,
            last_detected_at TIMESTAMPTZ,
            reported_event_count INTEGER NOT NULL DEFAULT 0,
            land_context TEXT NOT NULL,
            land_fractions JSONB NOT NULL DEFAULT '{}'::jsonb,
            physical_indicators JSONB NOT NULL DEFAULT '{}'::jsonb,
            exposure_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
            flags TEXT[] NOT NULL DEFAULT '{}'::text[],
            explanation TEXT NOT NULL,
            review_status TEXT NOT NULL DEFAULT 'unreviewed',
            within_region BOOLEAN NOT NULL DEFAULT true,
            is_current BOOLEAN NOT NULL DEFAULT true,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_inundation_hotspots_run_code UNIQUE (analysis_run_id, hotspot_code),
            CONSTRAINT ck_inundation_hotspots_geom_valid CHECK (ST_IsValid(geom)),
            CONSTRAINT ck_inundation_hotspots_area_pos CHECK (area_m2 > 0),
            CONSTRAINT ck_inundation_hotspots_evidence_class_valid CHECK (
                evidence_class IN (
                    'confirmed', 'satellite_indicated', 'reported', 'topographic_potential'
                )
            ),
            CONSTRAINT ck_inundation_hotspots_counts_nonneg CHECK (
                (observation_count IS NULL OR observation_count >= 0)
                AND (detection_count IS NULL OR detection_count >= 0)
                AND reported_event_count >= 0
            ),
            CONSTRAINT ck_inundation_hotspots_freq_ratio_range CHECK (
                frequency_ratio IS NULL OR (frequency_ratio >= 0.0 AND frequency_ratio <= 1.0)
            ),
            CONSTRAINT ck_inundation_hotspots_land_context_valid CHECK (
                land_context IN ('settlement', 'cropland', 'aquaculture', 'mixed', 'other')
            ),
            CONSTRAINT ck_inundation_hotspots_review_status_valid CHECK (
                review_status IN ('unreviewed', 'under_review', 'confirmed', 'rejected')
            )
        );
        CREATE INDEX ix_inundation_hotspots_geom
            ON public.inundation_hotspots USING gist (geom);
        CREATE INDEX ix_inundation_hotspots_centroid
            ON public.inundation_hotspots USING gist (centroid);
        CREATE INDEX ix_inundation_hotspots_filter
            ON public.inundation_hotspots (
                region_id, is_current, within_region, land_context, evidence_class, review_status
            );
        """
    )

    op.execute(
        """
        CREATE TABLE public.inundation_hotspot_areas (
            hotspot_id UUID NOT NULL REFERENCES public.inundation_hotspots(id) ON DELETE CASCADE,
            admin_area_id UUID NOT NULL
                REFERENCES public.administrative_areas(id) ON DELETE CASCADE,
            overlap_m2 DOUBLE PRECISION NOT NULL,
            CONSTRAINT pk_inundation_hotspot_areas PRIMARY KEY (hotspot_id, admin_area_id),
            CONSTRAINT ck_inundation_hotspot_areas_overlap_nonneg CHECK (overlap_m2 >= 0)
        );
        CREATE INDEX ix_inundation_hotspot_areas_admin_area_id
            ON public.inundation_hotspot_areas (admin_area_id);
        """
    )

    op.execute(
        """
        CREATE TABLE public.inundation_hotspot_evidence (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            hotspot_id UUID NOT NULL REFERENCES public.inundation_hotspots(id) ON DELETE CASCADE,
            evidence_type TEXT NOT NULL,
            flood_event_id UUID REFERENCES public.flood_events(id) ON DELETE CASCADE,
            flood_detection_id UUID,
            note TEXT,
            linked_by UUID REFERENCES public.users(id),
            linked_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_inundation_hotspot_evidence_type_valid CHECK (
                evidence_type IN ('flood_event', 'flood_detection', 'field_photo', 'document')
            )
        );
        CREATE INDEX ix_inundation_hotspot_evidence_hotspot_id
            ON public.inundation_hotspot_evidence (hotspot_id);
        CREATE UNIQUE INDEX uq_inundation_hotspot_evidence_event
            ON public.inundation_hotspot_evidence (hotspot_id, flood_event_id)
            WHERE flood_event_id IS NOT NULL;
        """
    )

    op.execute(
        """
        CREATE TABLE public.inundation_hotspot_reviews (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            hotspot_id UUID NOT NULL REFERENCES public.inundation_hotspots(id) ON DELETE RESTRICT,
            reviewer_id UUID NOT NULL REFERENCES public.users(id),
            from_status TEXT NOT NULL,
            to_status TEXT NOT NULL,
            reason TEXT NOT NULL,
            reviewed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_hotspot_reviews_from_status_valid CHECK (
                from_status IN ('unreviewed', 'under_review', 'confirmed', 'rejected')
            ),
            CONSTRAINT ck_hotspot_reviews_to_status_valid CHECK (
                to_status IN ('unreviewed', 'under_review', 'confirmed', 'rejected')
            ),
            CONSTRAINT ck_hotspot_reviews_reason_nonempty CHECK (
                length(trim(reason)) >= 5
            )
        );
        CREATE INDEX ix_inundation_hotspot_reviews_hotspot_reviewed
            ON public.inundation_hotspot_reviews (hotspot_id, reviewed_at DESC);
        CREATE TRIGGER trg_inundation_hotspot_reviews_append_only
            BEFORE UPDATE OR DELETE ON public.inundation_hotspot_reviews
            FOR EACH ROW EXECUTE FUNCTION public.prevent_append_only_mutation();
        """
    )

    # ------------------------------------------------------------------
    # 5. exposure_results & exposure_features (DATABASE_DESIGN §3.5)
    # ------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE public.exposure_results (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            analysis_run_id UUID NOT NULL REFERENCES public.analysis_runs(id) ON DELETE CASCADE,
            admin_area_id UUID REFERENCES public.administrative_areas(id) ON DELETE CASCADE,
            hazard_basis TEXT NOT NULL DEFAULT 'inundation_hotspots',
            land_scope TEXT NOT NULL DEFAULT 'all_active',
            exposure_type TEXT NOT NULL,
            facility_type TEXT,
            value DOUBLE PRECISION NOT NULL,
            unit TEXT NOT NULL,
            total_in_area DOUBLE PRECISION,
            uncertainty JSONB NOT NULL DEFAULT '{}'::jsonb,
            validation_status TEXT NOT NULL DEFAULT 'unvalidated',
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_exposure_results_hazard_basis_valid CHECK (
                hazard_basis IN (
                    'inundation_hotspots', 'detection_verified', 'detection_candidates',
                    'flood_event_polygons', 'susceptibility_class'
                )
            ),
            CONSTRAINT ck_exposure_results_land_scope_valid CHECK (
                land_scope IN ('all_active', 'settlement_and_mixed')
            ),
            CONSTRAINT ck_exposure_results_exposure_type_valid CHECK (
                exposure_type IN (
                    'buildings', 'building_area', 'population', 'facilities', 'road_length'
                )
            ),
            CONSTRAINT ck_exposure_results_unit_valid CHECK (
                unit IN ('count', 'm2', 'm', 'persons_estimated')
            ),
            CONSTRAINT ck_exposure_results_value_nonneg CHECK (
                value >= 0 AND (total_in_area IS NULL OR total_in_area >= 0)
            ),
            CONSTRAINT ck_exposure_results_validation_status_valid CHECK (
                validation_status IN ('unvalidated', 'partially_validated', 'validated')
            )
        );
        CREATE UNIQUE INDEX uq_exposure_results_dedupe
            ON public.exposure_results (
                analysis_run_id,
                COALESCE(admin_area_id, '00000000-0000-0000-0000-000000000000'::uuid),
                hazard_basis,
                land_scope,
                exposure_type,
                COALESCE(facility_type, '')
            );
        CREATE INDEX ix_exposure_results_run_area_scope
            ON public.exposure_results (analysis_run_id, admin_area_id, land_scope);
        """
    )

    op.execute(
        """
        CREATE TABLE public.exposure_features (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            analysis_run_id UUID NOT NULL REFERENCES public.analysis_runs(id) ON DELETE CASCADE,
            hotspot_id UUID REFERENCES public.inundation_hotspots(id) ON DELETE CASCADE,
            admin_area_id UUID REFERENCES public.administrative_areas(id) ON DELETE CASCADE,
            feature_table TEXT NOT NULL,
            feature_id TEXT NOT NULL,
            feature_subtype TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_exposure_features_table_valid CHECK (
                feature_table IN ('critical_facilities', 'buildings')
            )
        );
        CREATE UNIQUE INDEX uq_exposure_features_dedupe
            ON public.exposure_features (
                analysis_run_id,
                COALESCE(hotspot_id, '00000000-0000-0000-0000-000000000000'::uuid),
                feature_table,
                feature_id
            );
        CREATE INDEX ix_exposure_features_hotspot_id ON public.exposure_features (hotspot_id);
        CREATE INDEX ix_exposure_features_admin_area_id ON public.exposure_features (admin_area_id);
        """
    )

    # ------------------------------------------------------------------
    # 6. updated_at triggers, least-privilege grants, and methodology seeds
    # ------------------------------------------------------------------
    for table_name in _MUTABLE_P4_TABLES:
        op.execute(
            f"""
            CREATE TRIGGER trg_{table_name}_updated_at
                BEFORE UPDATE ON public.{table_name}
                FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
            """
        )

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fip_app') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE
                    public.rainfall_observations,
                    public.flood_events,
                    public.flood_event_areas,
                    public.inundation_hotspots,
                    public.inundation_hotspot_areas,
                    public.inundation_hotspot_evidence,
                    public.inundation_hotspot_reviews,
                    public.exposure_results,
                    public.exposure_features
                TO fip_app;
                GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO fip_app;
                REVOKE UPDATE, DELETE ON TABLE public.inundation_hotspot_reviews FROM fip_app;
            END IF;
        END
        $$;
        """
    )

    op.execute(
        """
        INSERT INTO public.methodologies (
            code, version, name, description, doc_path,
            default_parameters, limitations, status, validation_status
        ) VALUES
            (
                'inundation_hotspots', 'v0-prototype',
                'Klasifikasi Titik Rawan Genangan E1/E2/E3 (N5 + PostGIS)',
                'Poligon kandidat Sentinel-1 (MMU 5.000 m²) diperkaya E3 '
                || '(HAND/slope/jarak sungai) dan bukti kejadian E2 sesuai presisi lokasi.',
                'docs/methodology/inundation-hotspots-v0.md',
                jsonb_build_object(
                    'min_detections', 3,
                    'min_frequency_ratio', 0.05,
                    'min_mapping_unit_m2', 5000,
                    'metric_epsg', 32748
                ),
                'Belum divalidasi dengan data lapangan BPBD; rasio frekuensi adalah '
                || 'statistik observasi deskriptif, bukan probabilitas banjir.',
                'active', 'unvalidated'
            ),
            (
                'exposure_overlay', 'v0-prototype',
                'Overlay Paparan Bangunan, Penduduk & Fasilitas (EPSG:32748)',
                'Overlay spasial PostGIS EPSG:32748 terhadap ST_Union hotspot aktif '
                || '(tanpa hitung ganda) menggunakan Open Buildings v3, WorldPop, dan OSM.',
                'docs/methodology/inundation-hotspots-v0.md',
                jsonb_build_object(
                    'metric_epsg', 32748,
                    'building_rule', 'point_on_surface',
                    'population_rule', 'areal_proportion_union',
                    'facility_rule', 'point_within_hotspot'
                ),
                'Estimasi publik non-resmi (Open Buildings v3, WorldPop 2020, OSM); '
                || 'bukan data korban aktual atau sensus resmi BPS.',
                'active', 'unvalidated'
            )
        ON CONFLICT (code, version) DO NOTHING;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS public.exposure_features CASCADE")
    op.execute("DROP TABLE IF EXISTS public.exposure_results CASCADE")
    op.execute("DROP TABLE IF EXISTS public.inundation_hotspot_reviews CASCADE")
    op.execute("DROP TABLE IF EXISTS public.inundation_hotspot_evidence CASCADE")
    op.execute("DROP TABLE IF EXISTS public.inundation_hotspot_areas CASCADE")
    op.execute("DROP TABLE IF EXISTS public.inundation_hotspots CASCADE")
    op.execute("DROP TABLE IF EXISTS public.flood_event_areas CASCADE")
    op.execute("DROP TABLE IF EXISTS public.flood_events CASCADE")
    op.execute("DROP TABLE IF EXISTS public.rainfall_observations CASCADE")
    op.execute("DROP INDEX IF EXISTS public.ix_buildings_in_active_hotspot")
    op.execute("DROP INDEX IF EXISTS public.ix_buildings_geom_3857")
    op.execute("ALTER TABLE public.buildings DROP COLUMN IF EXISTS in_active_hotspot")
    op.execute(
        """
        DELETE FROM public.processing_logs
        WHERE job_id IN (
            SELECT id FROM public.processing_jobs
            WHERE job_type IN ('hotspot_import', 'event_import')
        );
        DELETE FROM public.analysis_runs
        WHERE methodology_id IN (
            SELECT id FROM public.methodologies
            WHERE (code, version) IN (
                ('inundation_hotspots', 'v0-prototype'),
                ('exposure_overlay', 'v0-prototype')
            )
        ) OR job_id IN (
            SELECT id FROM public.processing_jobs
            WHERE job_type IN ('hotspot_import', 'event_import')
        );
        DELETE FROM public.processing_jobs
        WHERE job_type IN ('hotspot_import', 'event_import');
        ALTER TABLE public.processing_jobs
            DROP CONSTRAINT IF EXISTS ck_processing_jobs_job_type_valid;
        ALTER TABLE public.processing_jobs
            ADD CONSTRAINT ck_processing_jobs_job_type_valid CHECK (
                job_type IN (
                    'vector_import', 'external_import', 'dem_ingest',
                    'terrain_derivatives', 'rainfall_ingest', 's1_scene_catalog',
                    's1_scene_export', 's1_flood_detection', 'exposure_analysis',
                    'risk_assessment', 'quality_check', 'freshness_check'
                )
            );
        """
    )
    op.execute(
        """
        DELETE FROM public.methodologies
        WHERE (code, version) IN (
            ('inundation_hotspots', 'v0-prototype'),
            ('exposure_overlay', 'v0-prototype')
        )
        """
    )
