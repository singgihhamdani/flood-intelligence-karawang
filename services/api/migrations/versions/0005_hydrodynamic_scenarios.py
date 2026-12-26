"""Hydrodynamic 2D scenarios schema: flood_scenarios and flood_scenario_frames (FR-17 Tier C).

Revision ID: 0005_hydrodynamic_scenarios
Revises: 0004_event_time_precision
Create Date: 2026-12-26 20:35:00+07:00
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0005_hydrodynamic_scenarios"
down_revision: str | Sequence[str] | None = "0004_event_time_precision"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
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
                    'scenario_import', 'quality_check', 'freshness_check'
                )
            );
        """
    )

    op.execute(
        """
        ALTER TABLE public.analysis_runs
            DROP CONSTRAINT IF EXISTS ck_analysis_runs_analysis_type_valid;
        ALTER TABLE public.analysis_runs
            ADD CONSTRAINT ck_analysis_runs_analysis_type_valid CHECK (
                analysis_type IN (
                    'terrain', 'hand', 'rainfall_aggregation', 'flood_detection',
                    'inundation_frequency', 'inundation_hotspots', 'exposure',
                    'risk_assessment', 'hand_scenario', 'hydrodynamic_2d',
                    'aoi_setup', 'hydro_units'
                )
            );
        """
    )

    op.execute(
        """
        CREATE TABLE public.flood_scenarios (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            region_id UUID NOT NULL REFERENCES public.regions(id),
            analysis_run_id UUID NOT NULL REFERENCES public.analysis_runs(id) ON DELETE RESTRICT,
            dataset_id UUID NOT NULL REFERENCES public.datasets(id) ON DELETE RESTRICT,
            slug TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL,
            description TEXT,
            engine_type TEXT NOT NULL,
            engine_version TEXT NOT NULL,
            scenario_category TEXT NOT NULL,
            calibration_status TEXT NOT NULL DEFAULT 'uncalibrated',
            is_operational BOOLEAN NOT NULL DEFAULT false,
            grid_resolution_m REAL NOT NULL,
            crs_epsg INTEGER NOT NULL DEFAULT 32748,
            vertical_datum TEXT NOT NULL DEFAULT 'EGM2008',
            simulation_start TIMESTAMPTZ NOT NULL,
            simulation_end TIMESTAMPTZ NOT NULL,
            timestep_seconds INTEGER NOT NULL DEFAULT 3600,
            boundary_conditions JSONB NOT NULL DEFAULT '{}'::jsonb,
            assumptions TEXT NOT NULL,
            limitations TEXT NOT NULL,
            validation_metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
            summary_stats JSONB NOT NULL DEFAULT '{}'::jsonb,
            village_impacts JSONB NOT NULL DEFAULT '[]'::jsonb,
            max_depth_asset_id UUID NOT NULL REFERENCES public.data_assets(id) ON DELETE RESTRICT,
            max_velocity_asset_id UUID REFERENCES public.data_assets(id) ON DELETE SET NULL,
            max_hazard_asset_id UUID REFERENCES public.data_assets(id) ON DELETE SET NULL,
            bbox geometry(Polygon, 4326),
            visibility TEXT NOT NULL DEFAULT 'internal',
            prototype_source BOOLEAN NOT NULL DEFAULT true,
            is_current BOOLEAN NOT NULL DEFAULT true,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            created_by UUID REFERENCES public.users(id),
            CONSTRAINT ck_flood_scenarios_engine_valid CHECK (
                engine_type IN ('sfincs', 'hec_ras_2d', 'anuga', 'other')
            ),
            CONSTRAINT ck_flood_scenarios_category_valid CHECK (
                scenario_category IN (
                    'historical_event', 'design_return_period', 'compound_flooding',
                    'intervention_test', 'exploratory_prototype'
                )
            ),
            CONSTRAINT ck_flood_scenarios_calibration_valid CHECK (
                calibration_status IN (
                    'uncalibrated', 'partially_calibrated', 'calibrated_validated'
                )
            ),
            CONSTRAINT ck_flood_scenarios_operational_validated CHECK (
                NOT is_operational OR calibration_status = 'calibrated_validated'
            ),
            CONSTRAINT ck_flood_scenarios_grid_pos CHECK (grid_resolution_m > 0),
            CONSTRAINT ck_flood_scenarios_timestep_pos CHECK (timestep_seconds > 0),
            CONSTRAINT ck_flood_scenarios_sim_window CHECK (simulation_end >= simulation_start),
            CONSTRAINT ck_flood_scenarios_visibility_valid CHECK (
                visibility IN ('internal', 'public')
            ),
            CONSTRAINT ck_flood_scenarios_prototype_not_public CHECK (
                NOT (prototype_source AND visibility = 'public')
            )
        );
        CREATE INDEX ix_flood_scenarios_region_current
            ON public.flood_scenarios (region_id, is_current, created_at DESC);
        CREATE INDEX ix_flood_scenarios_bbox
            ON public.flood_scenarios USING gist (bbox);
        CREATE TRIGGER trg_flood_scenarios_updated_at
            BEFORE UPDATE ON public.flood_scenarios
            FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
        """
    )

    op.execute(
        """
        CREATE TABLE public.flood_scenario_frames (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            scenario_id UUID NOT NULL REFERENCES public.flood_scenarios(id) ON DELETE CASCADE,
            frame_index INTEGER NOT NULL,
            step_time TIMESTAMPTZ NOT NULL,
            offset_hours REAL NOT NULL,
            depth_asset_id UUID NOT NULL REFERENCES public.data_assets(id) ON DELETE RESTRICT,
            velocity_asset_id UUID REFERENCES public.data_assets(id) ON DELETE SET NULL,
            inundated_area_ha DOUBLE PRECISION,
            max_depth_m REAL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_flood_scenario_frames_idx UNIQUE (scenario_id, frame_index),
            CONSTRAINT ck_flood_scenario_frames_idx_nonneg CHECK (frame_index >= 0)
        );
        CREATE INDEX ix_flood_scenario_frames_scenario_idx
            ON public.flood_scenario_frames (scenario_id, frame_index);
        """
    )

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fip_app') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE
                    public.flood_scenarios,
                    public.flood_scenario_frames
                TO fip_app;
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
        ) VALUES (
            'hydrodynamic_2d', 'v0-exploratory',
            'Pemodelan Hidrodinamika 2D Engine-Agnostic (SFINCS / HEC-RAS 2D)',
            'Simulasi perairan dangkal 2D menghasilkan kedalaman h(t) dan kecepatan v(t) '
            || 'dalam kontrak raster Float32 COG EPSG:32748 (FR-17 Tingkat C).',
            'PRD_Flood_Intelligence_Kabupaten_Karawang.md',
            jsonb_build_object(
                'primary_engine', 'sfincs',
                'supported_import_engines', jsonb_build_array('sfincs', 'hec_ras_2d', 'anuga'),
                'wet_depth_threshold_m', 0.05,
                'vertical_datum', 'EGM2008'
            ),
            'Simulasi eksplorasi tanpa data debit/TMA resmi BBWS (D-11/D-20), penampang tanggul '
            || '(D-21), dan pasang surut (D-25) wajib berstatus uncalibrated dan non-operasional.',
            'active', 'unvalidated'
        )
        ON CONFLICT (code, version) DO NOTHING;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS public.flood_scenario_frames CASCADE")
    op.execute("DROP TABLE IF EXISTS public.flood_scenarios CASCADE")
    op.execute(
        """
        DELETE FROM public.analysis_runs WHERE analysis_type = 'hydrodynamic_2d';
        ALTER TABLE public.analysis_runs
            DROP CONSTRAINT IF EXISTS ck_analysis_runs_analysis_type_valid;
        ALTER TABLE public.analysis_runs
            ADD CONSTRAINT ck_analysis_runs_analysis_type_valid CHECK (
                analysis_type IN (
                    'terrain', 'hand', 'rainfall_aggregation', 'flood_detection',
                    'inundation_frequency', 'inundation_hotspots', 'exposure',
                    'risk_assessment', 'hand_scenario', 'aoi_setup', 'hydro_units'
                )
            );
        """
    )
    op.execute(
        """
        DELETE FROM public.processing_logs
        WHERE job_id IN (
            SELECT id FROM public.processing_jobs WHERE job_type = 'scenario_import'
        );
        DELETE FROM public.processing_jobs WHERE job_type = 'scenario_import';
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
        DELETE FROM public.methodologies
        WHERE code = 'hydrodynamic_2d' AND version = 'v0-exploratory';
        """
    )
