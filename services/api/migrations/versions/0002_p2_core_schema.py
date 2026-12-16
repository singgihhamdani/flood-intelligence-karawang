"""P2 core schema: identity, audit, regions, catalog, jobs, reference layers, and seeds.

Revision ID: 0002_p2_core_schema
Revises: 0001_baseline
Create Date: 2026-12-16 10:25:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0002_p2_core_schema"
down_revision: str | Sequence[str] | None = "0001_baseline"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_MUTABLE_TABLES: tuple[str, ...] = (
    "users",
    "regions",
    "datasets",
    "processing_jobs",
    "data_assets",
    "map_layers",
    "methodologies",
    "analysis_runs",
    "administrative_areas",
    "hydrological_units",
    "rivers",
    "critical_facilities",
)


def upgrade() -> None:
    # ------------------------------------------------------------------
    # 1. Helper trigger for append-only tables (DATABASE_DESIGN §3.1)
    # ------------------------------------------------------------------
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.prevent_append_only_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION 'Table %.% is append-only; % is not allowed',
                TG_TABLE_SCHEMA, TG_TABLE_NAME, TG_OP;
        END;
        $$;
        """
    )

    # ------------------------------------------------------------------
    # 2. Identity & Audit (DATABASE_DESIGN §3.1)
    # ------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE public.roles (
            id SMALLINT PRIMARY KEY,
            code TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            description TEXT,
            CONSTRAINT ck_roles_code_valid CHECK (
                code IN ('admin', 'analyst', 'operator', 'viewer')
            )
        );
        """
    )

    op.execute(
        """
        CREATE TABLE public.users (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            email CITEXT NOT NULL UNIQUE,
            full_name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            is_active BOOLEAN NOT NULL DEFAULT true,
            last_login_at TIMESTAMPTZ,
            password_changed_at TIMESTAMPTZ,
            deactivated_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            created_by UUID REFERENCES public.users(id)
        );
        """
    )

    op.execute(
        """
        CREATE TABLE public.user_roles (
            user_id UUID NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
            role_id SMALLINT NOT NULL REFERENCES public.roles(id) ON DELETE RESTRICT,
            granted_by UUID REFERENCES public.users(id),
            granted_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT pk_user_roles PRIMARY KEY (user_id, role_id)
        );
        """
    )

    op.execute(
        """
        CREATE TABLE public.user_sessions (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
            token_hash TEXT NOT NULL UNIQUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            expires_at TIMESTAMPTZ NOT NULL,
            revoked_at TIMESTAMPTZ,
            ip_address INET,
            user_agent TEXT
        );
        CREATE INDEX ix_user_sessions_user_id ON public.user_sessions (user_id);
        """
    )

    op.execute(
        """
        CREATE TABLE public.audit_logs (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            occurred_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            actor_user_id UUID REFERENCES public.users(id),
            action TEXT NOT NULL,
            entity_type TEXT NOT NULL,
            entity_id TEXT,
            request_id TEXT,
            ip_address INET,
            details JSONB NOT NULL DEFAULT '{}'::jsonb
        );
        CREATE INDEX ix_audit_logs_occurred_at_brin
            ON public.audit_logs USING brin (occurred_at);
        CREATE INDEX ix_audit_logs_entity
            ON public.audit_logs (entity_type, entity_id);
        CREATE TRIGGER trg_audit_logs_append_only
            BEFORE UPDATE OR DELETE ON public.audit_logs
            FOR EACH ROW EXECUTE FUNCTION public.prevent_append_only_mutation();
        """
    )

    # ------------------------------------------------------------------
    # 3. Regions (ADR-027, DATABASE_DESIGN §3.2)
    # ------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE public.regions (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            code TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            province TEXT,
            admin_aoi geometry(MultiPolygon, 4326),
            detection_aoi geometry(MultiPolygon, 4326),
            hydro_aoi geometry(MultiPolygon, 4326),
            metric_epsg INTEGER NOT NULL,
            timezone TEXT NOT NULL DEFAULT 'Asia/Jakarta',
            default_view geometry(Polygon, 4326),
            hydro_view geometry(Polygon, 4326),
            settings JSONB NOT NULL DEFAULT '{}'::jsonb,
            is_active BOOLEAN NOT NULL DEFAULT true,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            created_by UUID REFERENCES public.users(id)
        );
        CREATE INDEX ix_regions_admin_aoi ON public.regions USING gist (admin_aoi);
        CREATE INDEX ix_regions_detection_aoi ON public.regions USING gist (detection_aoi);
        CREATE INDEX ix_regions_hydro_aoi ON public.regions USING gist (hydro_aoi);
        CREATE INDEX ix_regions_default_view ON public.regions USING gist (default_view);
        CREATE INDEX ix_regions_hydro_view ON public.regions USING gist (hydro_view);
        """
    )

    # ------------------------------------------------------------------
    # 4. Data Catalog & Processing (DATABASE_DESIGN §3.3)
    # ------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE public.datasets (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            slug TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            description TEXT,
            provider TEXT NOT NULL,
            source_type TEXT NOT NULL,
            source_reference TEXT,
            source_url TEXT,
            data_type TEXT NOT NULL,
            data_origin TEXT NOT NULL,
            layer_group TEXT,
            spatial_coverage geometry(Polygon, 4326),
            spatial_resolution_m REAL,
            resolution_note TEXT,
            temporal_resolution TEXT,
            temporal_coverage_start TIMESTAMPTZ,
            temporal_coverage_end TIMESTAMPTZ,
            native_crs TEXT,
            units TEXT,
            license TEXT NOT NULL,
            license_url TEXT,
            citation TEXT,
            usage_terms TEXT,
            limitations TEXT,
            status TEXT NOT NULL DEFAULT 'draft',
            quality_status TEXT NOT NULL DEFAULT 'unchecked',
            visibility TEXT NOT NULL DEFAULT 'internal',
            prototype_source BOOLEAN NOT NULL DEFAULT false,
            expected_update_interval INTERVAL,
            last_acquired_at TIMESTAMPTZ,
            last_processed_at TIMESTAMPTZ,
            is_demo BOOLEAN NOT NULL DEFAULT false,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            created_by UUID REFERENCES public.users(id),
            CONSTRAINT ck_datasets_source_type_valid CHECK (
                source_type IN (
                    'gee_collection', 'file_delivery', 'external_api',
                    'open_data_download', 'field_survey', 'derived', 'notebook', 'demo'
                )
            ),
            CONSTRAINT ck_datasets_data_type_valid CHECK (
                data_type IN ('raster', 'vector', 'tabular', 'timeseries')
            ),
            CONSTRAINT ck_datasets_data_origin_valid CHECK (
                data_origin IN (
                    'observed', 'reported', 'satellite_estimate',
                    'processed', 'modeled', 'demo'
                )
            ),
            CONSTRAINT ck_datasets_layer_group_valid CHECK (
                layer_group IS NULL OR layer_group IN (
                    'administrative', 'rivers_hydrology', 'elevation_terrain',
                    'rainfall', 'satellite_imagery', 'flood_events_detection',
                    'inundation_hotspots', 'buildings_population', 'risk_exposure'
                )
            ),
            CONSTRAINT ck_datasets_status_valid CHECK (
                status IN ('draft', 'processing', 'available', 'stale', 'failed', 'archived')
            ),
            CONSTRAINT ck_datasets_quality_status_valid CHECK (
                quality_status IN ('unchecked', 'passed', 'warning', 'failed')
            ),
            CONSTRAINT ck_datasets_visibility_valid CHECK (
                visibility IN ('internal', 'public')
            ),
            CONSTRAINT ck_datasets_is_demo_matches_origin CHECK (
                is_demo = (data_origin = 'demo')
            ),
            CONSTRAINT ck_datasets_prototype_not_public CHECK (
                NOT (prototype_source AND visibility = 'public')
            ),
            CONSTRAINT ck_datasets_license_non_empty CHECK (
                length(trim(license)) > 0
            )
        );
        CREATE INDEX ix_datasets_spatial_coverage ON public.datasets USING gist (spatial_coverage);
        """
    )

    op.execute(
        """
        CREATE TABLE public.processing_jobs (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            job_type TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'queued',
            idempotency_key TEXT NOT NULL,
            parameters JSONB NOT NULL DEFAULT '{}'::jsonb,
            requested_by UUID REFERENCES public.users(id),
            queued_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            started_at TIMESTAMPTZ,
            finished_at TIMESTAMPTZ,
            attempt SMALLINT NOT NULL DEFAULT 1,
            max_attempts SMALLINT NOT NULL DEFAULT 3,
            progress REAL NOT NULL DEFAULT 0,
            celery_task_id TEXT,
            error_code TEXT,
            error_message TEXT,
            result_summary JSONB,
            parent_job_id UUID REFERENCES public.processing_jobs(id),
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_processing_jobs_job_type_valid CHECK (
                job_type IN (
                    'vector_import', 'external_import', 'dem_ingest',
                    'terrain_derivatives', 'rainfall_ingest', 's1_scene_catalog',
                    's1_scene_export', 's1_flood_detection', 'exposure_analysis',
                    'risk_assessment', 'quality_check', 'freshness_check'
                )
            ),
            CONSTRAINT ck_processing_jobs_status_valid CHECK (
                status IN ('queued', 'running', 'completed', 'failed', 'cancelled')
            ),
            CONSTRAINT ck_processing_jobs_progress_range CHECK (
                progress >= 0 AND progress <= 100
            )
        );
        CREATE UNIQUE INDEX uq_processing_jobs_active_idempotency
            ON public.processing_jobs (idempotency_key)
            WHERE status IN ('queued', 'running', 'completed');
        CREATE INDEX ix_processing_jobs_status_queued
            ON public.processing_jobs (status, queued_at);
        CREATE INDEX ix_processing_jobs_type_created
            ON public.processing_jobs (job_type, created_at);
        """
    )

    op.execute(
        """
        CREATE TABLE public.processing_logs (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            job_id UUID NOT NULL REFERENCES public.processing_jobs(id) ON DELETE RESTRICT,
            logged_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            level TEXT NOT NULL DEFAULT 'info',
            step TEXT,
            message TEXT NOT NULL,
            context JSONB,
            CONSTRAINT ck_processing_logs_level_valid CHECK (
                level IN ('debug', 'info', 'warning', 'error')
            )
        );
        CREATE INDEX ix_processing_logs_job_logged
            ON public.processing_logs (job_id, logged_at);
        CREATE INDEX ix_processing_logs_logged_at_brin
            ON public.processing_logs USING brin (logged_at);
        CREATE TRIGGER trg_processing_logs_append_only
            BEFORE UPDATE OR DELETE ON public.processing_logs
            FOR EACH ROW EXECUTE FUNCTION public.prevent_append_only_mutation();
        """
    )

    op.execute(
        """
        CREATE TABLE public.data_assets (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            dataset_id UUID NOT NULL REFERENCES public.datasets(id) ON DELETE RESTRICT,
            version INTEGER NOT NULL DEFAULT 1,
            asset_key TEXT NOT NULL,
            time_index INTEGER,
            asset_type TEXT NOT NULL,
            storage_uri TEXT,
            checksum_sha256 TEXT,
            size_bytes BIGINT,
            crs_epsg INTEGER,
            source_crs TEXT,
            bbox geometry(Polygon, 4326),
            resolution_m REAL,
            acquisition_start TIMESTAMPTZ,
            acquisition_end TIMESTAMPTZ,
            acquired_at TIMESTAMPTZ,
            processed_at TIMESTAMPTZ,
            produced_by_job_id UUID REFERENCES public.processing_jobs(id),
            parameters JSONB,
            raster_metadata JSONB,
            status TEXT NOT NULL DEFAULT 'processing',
            is_current BOOLEAN NOT NULL DEFAULT true,
            superseded_by_id UUID REFERENCES public.data_assets(id),
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            created_by UUID REFERENCES public.users(id),
            CONSTRAINT uq_data_assets_version UNIQUE (dataset_id, asset_key, version),
            CONSTRAINT ck_data_assets_asset_type_valid CHECK (
                asset_type IN (
                    'cog', 'geojson', 'geoparquet', 'geopackage',
                    'shapefile_zip', 'csv', 'pdf', 'image', 'gee_reference'
                )
            ),
            CONSTRAINT ck_data_assets_storage_uri_required CHECK (
                asset_type = 'gee_reference' OR storage_uri IS NOT NULL
            ),
            CONSTRAINT ck_data_assets_status_valid CHECK (
                status IN ('processing', 'available', 'failed', 'superseded', 'archived')
            )
        );
        CREATE INDEX ix_data_assets_dataset_id ON public.data_assets (dataset_id);
        CREATE INDEX ix_data_assets_bbox ON public.data_assets USING gist (bbox);
        CREATE UNIQUE INDEX uq_data_assets_current
            ON public.data_assets (dataset_id, asset_key)
            WHERE is_current = true;
        """
    )

    op.execute(
        """
        CREATE TABLE public.map_layers (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            slug TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            group_code TEXT NOT NULL,
            dataset_id UUID NOT NULL REFERENCES public.datasets(id) ON DELETE RESTRICT,
            current_asset_id UUID REFERENCES public.data_assets(id),
            layer_type TEXT NOT NULL,
            source_config JSONB NOT NULL DEFAULT '{}'::jsonb,
            style JSONB NOT NULL DEFAULT '{}'::jsonb,
            legend JSONB NOT NULL DEFAULT '{}'::jsonb,
            is_temporal BOOLEAN NOT NULL DEFAULT false,
            temporal_config JSONB,
            default_visible BOOLEAN NOT NULL DEFAULT false,
            default_opacity REAL NOT NULL DEFAULT 0.8,
            min_zoom REAL NOT NULL DEFAULT 0.0,
            max_zoom REAL NOT NULL DEFAULT 20.0,
            sort_order INTEGER NOT NULL DEFAULT 100,
            status TEXT NOT NULL DEFAULT 'draft',
            visibility TEXT NOT NULL DEFAULT 'internal',
            published_at TIMESTAMPTZ,
            published_by UUID REFERENCES public.users(id),
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            created_by UUID REFERENCES public.users(id),
            CONSTRAINT ck_map_layers_group_code_valid CHECK (
                group_code IN (
                    'administrative', 'rivers_hydrology', 'elevation_terrain',
                    'rainfall', 'satellite_imagery', 'flood_events_detection',
                    'inundation_hotspots', 'buildings_population', 'risk_exposure'
                )
            ),
            CONSTRAINT ck_map_layers_layer_type_valid CHECK (
                layer_type IN ('geojson', 'vector_tiles', 'raster_tiles', 'gee_tiles')
            ),
            CONSTRAINT ck_map_layers_opacity_range CHECK (
                default_opacity >= 0.0 AND default_opacity <= 1.0
            ),
            CONSTRAINT ck_map_layers_status_valid CHECK (
                status IN ('draft', 'processing', 'available', 'stale', 'failed', 'archived')
            ),
            CONSTRAINT ck_map_layers_visibility_valid CHECK (
                visibility IN ('internal', 'public')
            ),
            CONSTRAINT ck_map_layers_published_requires_available CHECK (
                published_at IS NULL OR status = 'available'
            )
        );
        """
    )

    op.execute(
        """
        CREATE TABLE public.data_quality_checks (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            dataset_id UUID NOT NULL REFERENCES public.datasets(id) ON DELETE CASCADE,
            asset_id UUID REFERENCES public.data_assets(id) ON DELETE SET NULL,
            job_id UUID REFERENCES public.processing_jobs(id) ON DELETE SET NULL,
            check_type TEXT NOT NULL,
            result TEXT NOT NULL,
            metric_value DOUBLE PRECISION,
            threshold TEXT,
            details JSONB,
            checked_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_data_quality_checks_check_type_valid CHECK (
                check_type IN (
                    'null_values', 'duplicates', 'geometry_validity', 'crs', 'extent',
                    'date_range', 'attribute_consistency', 'nodata_ratio',
                    'cog_validity', 'freshness', 'value_range', 'manifest'
                )
            ),
            CONSTRAINT ck_data_quality_checks_result_valid CHECK (
                result IN ('passed', 'warning', 'failed')
            )
        );
        CREATE INDEX ix_data_quality_checks_dataset_checked
            ON public.data_quality_checks (dataset_id, checked_at);
        """
    )

    op.execute(
        """
        CREATE TABLE public.methodologies (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            code TEXT NOT NULL,
            version TEXT NOT NULL,
            name TEXT NOT NULL,
            description TEXT,
            doc_path TEXT,
            parameters_schema JSONB,
            default_parameters JSONB,
            limitations TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'draft',
            validation_status TEXT NOT NULL DEFAULT 'unvalidated',
            validation_summary JSONB,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            created_by UUID REFERENCES public.users(id),
            CONSTRAINT uq_methodologies_code_version UNIQUE (code, version),
            CONSTRAINT ck_methodologies_status_valid CHECK (
                status IN ('draft', 'active', 'deprecated')
            ),
            CONSTRAINT ck_methodologies_validation_status_valid CHECK (
                validation_status IN ('unvalidated', 'partially_validated', 'validated')
            )
        );
        """
    )

    op.execute(
        """
        CREATE TABLE public.analysis_runs (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            analysis_type TEXT NOT NULL,
            region_id UUID NOT NULL REFERENCES public.regions(id),
            methodology_id UUID NOT NULL REFERENCES public.methodologies(id),
            job_id UUID REFERENCES public.processing_jobs(id),
            parameters JSONB NOT NULL DEFAULT '{}'::jsonb,
            aoi geometry(MultiPolygon, 4326),
            period_start TIMESTAMPTZ,
            period_end TIMESTAMPTZ,
            status TEXT NOT NULL DEFAULT 'running',
            data_origin TEXT NOT NULL DEFAULT 'processed',
            validation_status TEXT NOT NULL DEFAULT 'unvalidated',
            summary JSONB,
            limitations TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            created_by UUID REFERENCES public.users(id),
            CONSTRAINT ck_analysis_runs_analysis_type_valid CHECK (
                analysis_type IN (
                    'terrain', 'hand', 'rainfall_aggregation', 'flood_detection',
                    'inundation_frequency', 'inundation_hotspots', 'exposure',
                    'risk_assessment', 'hand_scenario', 'aoi_setup', 'hydro_units'
                )
            ),
            CONSTRAINT ck_analysis_runs_status_valid CHECK (
                status IN ('running', 'completed', 'failed', 'archived')
            ),
            CONSTRAINT ck_analysis_runs_data_origin_valid CHECK (
                data_origin IN ('processed', 'modeled', 'satellite_estimate')
            ),
            CONSTRAINT ck_analysis_runs_validation_status_valid CHECK (
                validation_status IN ('unvalidated', 'partially_validated', 'validated')
            )
        );
        CREATE INDEX ix_analysis_runs_aoi ON public.analysis_runs USING gist (aoi);
        """
    )

    op.execute(
        """
        CREATE TABLE public.analysis_run_inputs (
            analysis_run_id UUID NOT NULL REFERENCES public.analysis_runs(id) ON DELETE CASCADE,
            asset_id UUID NOT NULL REFERENCES public.data_assets(id) ON DELETE RESTRICT,
            input_role TEXT NOT NULL,
            CONSTRAINT pk_analysis_run_inputs PRIMARY KEY (analysis_run_id, asset_id)
        );
        """
    )

    # ------------------------------------------------------------------
    # 5. Reference Geospatial Tables (DATABASE_DESIGN §3.2)
    # ------------------------------------------------------------------
    op.execute(
        """
        CREATE TABLE public.administrative_areas (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            code TEXT NOT NULL,
            name TEXT NOT NULL,
            level TEXT NOT NULL,
            village_type TEXT,
            region_id UUID NOT NULL REFERENCES public.regions(id),
            parent_id UUID REFERENCES public.administrative_areas(id),
            geom geometry(MultiPolygon, 4326) NOT NULL,
            geom_display geometry(MultiPolygon, 4326),
            area_m2 DOUBLE PRECISION,
            source_asset_id UUID NOT NULL REFERENCES public.data_assets(id),
            valid_from DATE NOT NULL,
            valid_to DATE,
            is_current BOOLEAN NOT NULL DEFAULT true,
            attributes JSONB,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            created_by UUID REFERENCES public.users(id),
            CONSTRAINT uq_administrative_areas_code_valid_from UNIQUE (code, valid_from),
            CONSTRAINT ck_administrative_areas_level_valid CHECK (
                level IN ('province', 'regency', 'city', 'district', 'village')
            ),
            CONSTRAINT ck_administrative_areas_village_type_valid CHECK (
                village_type IS NULL OR village_type IN ('desa', 'kelurahan')
            ),
            CONSTRAINT ck_administrative_areas_geom_valid CHECK (ST_IsValid(geom))
        );
        CREATE INDEX ix_administrative_areas_code ON public.administrative_areas (code);
        CREATE INDEX ix_administrative_areas_geom
            ON public.administrative_areas USING gist (geom);
        CREATE INDEX ix_administrative_areas_geom_display
            ON public.administrative_areas USING gist (geom_display);
        CREATE INDEX ix_administrative_areas_name_trgm
            ON public.administrative_areas USING gin (name gin_trgm_ops);
        CREATE INDEX ix_administrative_areas_current
            ON public.administrative_areas (region_id, level)
            WHERE is_current = true;
        """
    )

    op.execute(
        """
        CREATE TABLE public.hydrological_units (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            region_id UUID NOT NULL REFERENCES public.regions(id),
            code TEXT NOT NULL,
            name TEXT NOT NULL,
            level TEXT NOT NULL,
            parent_id UUID REFERENCES public.hydrological_units(id),
            role TEXT,
            geom geometry(MultiPolygon, 4326) NOT NULL,
            area_m2 DOUBLE PRECISION,
            source_asset_id UUID NOT NULL REFERENCES public.data_assets(id),
            is_current BOOLEAN NOT NULL DEFAULT true,
            attributes JSONB,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            created_by UUID REFERENCES public.users(id),
            CONSTRAINT uq_hydrological_units_region_code UNIQUE (region_id, code),
            CONSTRAINT ck_hydrological_units_level_valid CHECK (
                level IN ('basin', 'sub_basin', 'catchment')
            ),
            CONSTRAINT ck_hydrological_units_role_valid CHECK (
                role IS NULL OR role IN ('upstream', 'reservoir_zone', 'downstream', 'local')
            ),
            CONSTRAINT ck_hydrological_units_geom_valid CHECK (ST_IsValid(geom))
        );
        CREATE INDEX ix_hydrological_units_geom ON public.hydrological_units USING gist (geom);
        """
    )

    op.execute(
        """
        CREATE TABLE public.rivers (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            region_id UUID NOT NULL REFERENCES public.regions(id),
            name TEXT,
            river_class TEXT,
            geom geometry(MultiLineString, 4326) NOT NULL,
            length_m DOUBLE PRECISION,
            source_asset_id UUID NOT NULL REFERENCES public.data_assets(id),
            source_feature_id TEXT,
            attributes JSONB,
            is_current BOOLEAN NOT NULL DEFAULT true,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_rivers_asset_feature UNIQUE (source_asset_id, source_feature_id),
            CONSTRAINT ck_rivers_geom_valid CHECK (ST_IsValid(geom))
        );
        CREATE INDEX ix_rivers_geom ON public.rivers USING gist (geom);
        CREATE INDEX ix_rivers_region_current ON public.rivers (region_id, is_current);
        """
    )

    op.execute(
        """
        CREATE TABLE public.critical_facilities (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            region_id UUID NOT NULL REFERENCES public.regions(id),
            name TEXT,
            facility_type TEXT NOT NULL,
            geom geometry(Point, 4326) NOT NULL,
            admin_area_id UUID REFERENCES public.administrative_areas(id),
            source_asset_id UUID NOT NULL REFERENCES public.data_assets(id),
            source_feature_id TEXT,
            verification_status TEXT NOT NULL DEFAULT 'unverified',
            attributes JSONB,
            is_current BOOLEAN NOT NULL DEFAULT true,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_critical_facilities_asset_feature UNIQUE (
                source_asset_id, source_feature_id
            ),
            CONSTRAINT ck_critical_facilities_facility_type_valid CHECK (
                facility_type IN (
                    'school', 'hospital', 'puskesmas', 'clinic',
                    'fire_station', 'police', 'government_office',
                    'evacuation_site', 'other'
                )
            ),
            CONSTRAINT ck_critical_facilities_verification_status_valid CHECK (
                verification_status IN ('unverified', 'verified')
            )
        );
        CREATE INDEX ix_critical_facilities_geom ON public.critical_facilities USING gist (geom);
        CREATE INDEX ix_critical_facilities_region_type
            ON public.critical_facilities (region_id, facility_type);
        CREATE INDEX ix_critical_facilities_admin_area_id
            ON public.critical_facilities (admin_area_id);
        """
    )

    op.execute(
        """
        CREATE TABLE public.buildings (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            region_id UUID NOT NULL REFERENCES public.regions(id),
            geom geometry(MultiPolygon, 4326) NOT NULL,
            area_m2 DOUBLE PRECISION,
            building_type TEXT,
            confidence REAL,
            admin_area_id UUID REFERENCES public.administrative_areas(id),
            source_asset_id UUID NOT NULL REFERENCES public.data_assets(id),
            source_feature_id TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_buildings_asset_feature UNIQUE (source_asset_id, source_feature_id)
        );
        CREATE INDEX ix_buildings_geom ON public.buildings USING gist (geom);
        CREATE INDEX ix_buildings_admin_area_id ON public.buildings (admin_area_id);
        CREATE INDEX ix_buildings_source_asset_id ON public.buildings (source_asset_id);
        """
    )

    op.execute(
        """
        CREATE TABLE public.population_grids (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            region_id UUID NOT NULL REFERENCES public.regions(id),
            geom geometry(Polygon, 4326) NOT NULL,
            population DOUBLE PRECISION NOT NULL,
            reference_year SMALLINT NOT NULL,
            cell_size_m REAL,
            admin_area_id UUID REFERENCES public.administrative_areas(id),
            source_asset_id UUID NOT NULL REFERENCES public.data_assets(id),
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_population_grids_geom ON public.population_grids USING gist (geom);
        CREATE INDEX ix_population_grids_admin_area_id ON public.population_grids (admin_area_id);
        CREATE INDEX ix_population_grids_source_asset_id
            ON public.population_grids (source_asset_id);
        """
    )

    # ------------------------------------------------------------------
    # 6. Attach updated_at triggers on mutable tables
    # ------------------------------------------------------------------
    for table_name in _MUTABLE_TABLES:
        op.execute(
            f"""
            CREATE TRIGGER trg_{table_name}_updated_at
                BEFORE UPDATE ON public.{table_name}
                FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
            """
        )

    # ------------------------------------------------------------------
    # 7. Least-privilege role grants (DATABASE_DESIGN §7)
    # ------------------------------------------------------------------
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fip_app') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO fip_app;
                GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO fip_app;
                REVOKE UPDATE, DELETE ON TABLE public.audit_logs FROM fip_app;
                REVOKE UPDATE, DELETE ON TABLE public.processing_logs FROM fip_app;
            END IF;

            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fip_tiler') THEN
                GRANT SELECT ON TABLE public.data_assets, public.map_layers TO fip_tiler;
            END IF;
        END
        $$;
        """
    )

    # ------------------------------------------------------------------
    # 8. Mandatory reference seeds (roles, Karawang region, methodologies)
    # ------------------------------------------------------------------
    op.execute(
        """
        INSERT INTO public.roles (id, code, name, description) VALUES
            (
                1, 'admin', 'Administrator',
                'Akses penuh: kelola pengguna, role, audit, data, dan layer.'
            ),
            (
                2, 'analyst', 'GIS / Flood Analyst',
                'Kelola dataset, impor data, analisis, dan review titik rawan.'
            ),
            (
                3, 'operator', 'Operator Lapangan / BPBD',
                'Catat kejadian banjir dan review kandidat genangan.'
            ),
            (
                4, 'viewer', 'Viewer / Decision Maker',
                'Akses baca dashboard, peta, titik rawan, hujan, dan katalog.'
            )
        ON CONFLICT (code) DO NOTHING;
        """
    )

    op.execute(
        """
        INSERT INTO public.regions (
            code, name, province, metric_epsg, timezone,
            default_view, hydro_view, settings, is_active
        ) VALUES (
            'karawang',
            'Kabupaten Karawang',
            'Jawa Barat',
            32748,
            'Asia/Jakarta',
            ST_MakeEnvelope(107.08, -6.60, 107.65, -5.93, 4326),
            ST_MakeEnvelope(106.95, -7.25, 107.95, -5.85, 4326),
            jsonb_build_object(
                'metric_crs_name', 'WGS 84 / UTM zone 48S',
                'admin_hierarchy', jsonb_build_array('regency', 'district', 'village'),
                'default_view_is_approximate', true,
                'default_view_note',
                    'Bbox perkiraan sementara Karawang sebelum batas administrasi diimpor.',
                'hydro_view_is_approximate', true,
                'hydro_view_note',
                    'Bbox perkiraan DAS Citarum dan DAS lokal sebelum HydroBASINS diimpor.',
                'detection_buffer_km', 3.0,
                'sentinel1_analysis_window_years', 3,
                'sentinel1_baseline_reference_period', '2017-2023',
                'hotspot_min_mapping_unit_m2', 5000,
                'prototype_disclaimer',
                    'Prototype — sebagian data bersumber publik non-resmi; bukan peringatan resmi.'
            ),
            true
        )
        ON CONFLICT (code) DO NOTHING;
        """
    )

    op.execute(
        """
        INSERT INTO public.methodologies (
            code, version, name, description, doc_path,
            default_parameters, limitations, status, validation_status
        ) VALUES
            (
                'aoi_setup', 'v0-prototype',
                'Setup Wilayah Analisis Karawang (N0)',
                'Pembentukan admin_aoi dan detection_aoi (buffer 3 km EPSG:32748) dari HDX.',
                'notebooks/00_setup_and_aoi.ipynb',
                '{"metric_epsg": 32748, "detection_buffer_km": 3.0}'::jsonb,
                'Berbasis batas publik non-resmi HDX COD-AB; diganti saat batas BIG tersedia.',
                'active', 'unvalidated'
            ),
            (
                'hydro_units_hydrobasins', 'v0-prototype',
                'Unit Hidrologis HydroBASINS Level 8 (N1)',
                'Seleksi sub-DAS Citarum & lokal serta klasifikasi hulu/waduk/hilir/lokal.',
                'notebooks/01_hydrological_units.ipynb',
                '{"hybas_level": 8, "include_full_main_basins": true}'::jsonb,
                'Model global HydroBASINS (bukan batas resmi KLHK/BBWS); tanpa kanal irigasi.',
                'active', 'unvalidated'
            ),
            (
                'terrain_and_hand', 'v0-prototype',
                'DEM Copernicus GLO-30, Turunan Topografi & HAND MERIT (N2)',
                'COG EPSG:32748: DEM 30 m, slope, hillshade, elevasi relatif 500 m, HAND 90 m.',
                'notebooks/02_dem_terrain.ipynb',
                '{"dem_scale_m": 30, "hand_scale_m": 90, "local_relief_radius_m": 500}'::jsonb,
                'GLO-30 terbatas di dataran banjir datar; HAND 90 m kasar (CC-BY-NC 4.0).',
                'active', 'unvalidated'
            ),
            (
                'rainfall_zonal_chirps', 'v0-prototype',
                'Agregasi Zonal Hujan Harian CHIRPS V3 (N3)',
                'Rata-rata zonal harian CHIRPS V3 (UTC) per sub-DAS dan kecamatan Karawang.',
                'notebooks/03_rainfall_chirps.ipynb',
                '{"window_years": 3, "scale_m": 5566, "aggregation_tz": "UTC"}'::jsonb,
                'Estimasi satelit ~5,5 km (bukan BMKG); hujan hulu diredam kaskade waduk.',
                'active', 'unvalidated'
            )
        ON CONFLICT (code, version) DO NOTHING;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS public.population_grids CASCADE")
    op.execute("DROP TABLE IF EXISTS public.buildings CASCADE")
    op.execute("DROP TABLE IF EXISTS public.critical_facilities CASCADE")
    op.execute("DROP TABLE IF EXISTS public.rivers CASCADE")
    op.execute("DROP TABLE IF EXISTS public.hydrological_units CASCADE")
    op.execute("DROP TABLE IF EXISTS public.administrative_areas CASCADE")
    op.execute("DROP TABLE IF EXISTS public.analysis_run_inputs CASCADE")
    op.execute("DROP TABLE IF EXISTS public.analysis_runs CASCADE")
    op.execute("DROP TABLE IF EXISTS public.methodologies CASCADE")
    op.execute("DROP TABLE IF EXISTS public.data_quality_checks CASCADE")
    op.execute("DROP TABLE IF EXISTS public.map_layers CASCADE")
    op.execute("DROP TABLE IF EXISTS public.data_assets CASCADE")
    op.execute("DROP TABLE IF EXISTS public.processing_logs CASCADE")
    op.execute("DROP TABLE IF EXISTS public.processing_jobs CASCADE")
    op.execute("DROP TABLE IF EXISTS public.datasets CASCADE")
    op.execute("DROP TABLE IF EXISTS public.regions CASCADE")
    op.execute("DROP TABLE IF EXISTS public.audit_logs CASCADE")
    op.execute("DROP TABLE IF EXISTS public.user_sessions CASCADE")
    op.execute("DROP TABLE IF EXISTS public.user_roles CASCADE")
    op.execute("DROP TABLE IF EXISTS public.users CASCADE")
    op.execute("DROP TABLE IF EXISTS public.roles CASCADE")
    op.execute("DROP FUNCTION IF EXISTS public.prevent_append_only_mutation()")
