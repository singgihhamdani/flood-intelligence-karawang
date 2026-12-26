# DATABASE DESIGN — Flood Intelligence Platform

| Item | Detail |
|---|---|
| Versi dokumen | 0.3 (revisi Karawang — disetujui pemilik produk 16 Des 2026) |
| DBMS | PostgreSQL 17 + PostGIS 3.5 (versi final dipin di Phase 0) |
| Ekstensi | `postgis`, `citext` (email case-insensitive), `pg_trgm` (pencarian nama wilayah) |
| ORM / migration | SQLAlchemy 2 + GeoAlchemy2, Alembic |
| Sumber | [PRD_Flood_Intelligence_Kabupaten_Karawang.md](PRD_Flood_Intelligence_Kabupaten_Karawang.md) (PRD v1.1 mandiri) — dokumen ini adalah *physical schema* aktif |

---

## 1. Prinsip Desain

| # | Prinsip | Implementasi |
|---|---|---|
| 1 | Primary key konsisten | `UUID` (`gen_random_uuid()`) untuk entitas bisnis; `BIGINT GENERATED ALWAYS AS IDENTITY` untuk tabel bervolume tinggi/append-only (log, observasi, bangunan, sel populasi) — ADR-012 |
| 2 | SRID eksplisit | Semua geometri `geometry(<Type>, 4326)`; perhitungan metrik di CRS metrik wilayah (`regions.metric_epsg`; Karawang: **EPSG:32748**, ADR-006). Tidak ada kolom geometri tanpa SRID |
| 2b | Region-aware | Entitas utama memiliki `region_id` (ADR-027) |
| 3 | Indeks spasial | GiST index untuk setiap kolom geometri |
| 4 | Waktu | Semua timestamp `TIMESTAMPTZ` (disimpan UTC). Tampilan WIB (Asia/Jakarta) di aplikasi — ADR-013 |
| 5 | Enum | `TEXT` + `CHECK` constraint (bukan PostgreSQL `ENUM`) agar penambahan nilai mudah dimigrasi; dicerminkan oleh `Enum` Python — ADR-011 |
| 6 | Raster | Tidak disimpan di database. Database menyimpan `storage_uri`, checksum, CRS, bbox, resolusi, dan lineage |
| 7 | Jejak data | Data tidak dihapus fisik saat diperbarui: versi baru + `superseded_by` / `is_current` / `status='archived'` (FR-15) |
| 8 | Lineage | Setiap hasil olahan merujuk ke `data_assets` input, `methodologies` (versi), parameter, dan `processing_jobs` |
| 9 | Asal data | Kolom `data_origin` pada dataset dan hasil (ADR-010): `observed`, `reported`, `satellite_estimate`, `processed`, `modeled`, `demo` |
| 10 | Kolom audit standar | `created_at`, `updated_at` (trigger), `created_by` (FK users, nullable untuk proses sistem) pada tabel yang dapat diubah |
| 11 | Validitas geometri | `CHECK (ST_IsValid(geom))` pada tabel referensi; data invalid diperbaiki saat import (`ST_MakeValid`) dan perbaikannya dicatat di `data_quality_checks` |

---

## 2. Gambaran Domain (ERD)

### 2.1 Identity & Audit

```mermaid
erDiagram
    users ||--o{ user_roles : has
    roles ||--o{ user_roles : grants
    users ||--o{ user_sessions : owns
    users ||--o{ audit_logs : performs
    users {
        uuid id PK
        citext email UK
        text full_name
        text password_hash
        bool is_active
    }
    roles {
        smallint id PK
        text code UK
        text name
    }
    user_roles {
        uuid user_id PK,FK
        smallint role_id PK,FK
        uuid granted_by FK
    }
    user_sessions {
        uuid id PK
        uuid user_id FK
        text token_hash UK
        timestamptz expires_at
        timestamptz revoked_at
    }
    audit_logs {
        bigint id PK
        uuid actor_user_id FK
        text action
        text entity_type
        text entity_id
        jsonb details
    }
```

### 2.2 Data Catalog & Processing

```mermaid
erDiagram
    datasets ||--o{ data_assets : versions
    datasets ||--o{ map_layers : displayed_as
    data_assets ||--o{ map_layers : current_asset
    processing_jobs ||--o{ data_assets : produces
    processing_jobs ||--o{ processing_logs : logs
    datasets ||--o{ data_quality_checks : checked
    data_assets ||--o{ data_quality_checks : checked
    methodologies ||--o{ analysis_runs : applied_in
    processing_jobs ||--o{ analysis_runs : executes
    analysis_runs ||--o{ analysis_run_inputs : uses
    data_assets ||--o{ analysis_run_inputs : input
    datasets {
        uuid id PK
        text slug UK
        text data_type
        text data_origin
        text status
        text quality_status
        text visibility
    }
    data_assets {
        uuid id PK
        uuid dataset_id FK
        int version
        text storage_uri
        int crs_epsg
        bool is_current
    }
    map_layers {
        uuid id PK
        text slug UK
        text group_code
        text layer_type
        jsonb style
        jsonb legend
    }
    processing_jobs {
        uuid id PK
        text job_type
        text status
        text idempotency_key
        jsonb parameters
    }
    analysis_runs {
        uuid id PK
        text analysis_type
        uuid methodology_id FK
        text validation_status
    }
```

### 2.3 Reference, Monitoring, Analysis

```mermaid
erDiagram
    regions ||--o{ administrative_areas : scopes
    regions ||--o{ hydrological_units : scopes
    regions ||--o{ inundation_hotspots : scopes
    administrative_areas ||--o{ administrative_areas : parent_of
    hydrological_units ||--o{ hydrological_units : parent_of
    administrative_areas ||--o{ critical_facilities : contains
    administrative_areas ||--o{ rainfall_observations : zonal_unit
    hydrological_units ||--o{ rainfall_observations : zonal_unit
    monitoring_stations ||--o{ rainfall_observations : measures
    monitoring_stations ||--o{ water_level_observations : measures
    monitoring_stations ||--o{ reservoir_observations : measures
    flood_events ||--o{ flood_event_areas : located_in
    administrative_areas ||--o{ flood_event_areas : contains
    flood_events ||--o{ flood_event_evidence : supported_by
    analysis_runs ||--o{ flood_detections : produces
    satellite_scenes ||--o{ flood_detections : post_scene
    flood_detections ||--o{ flood_detection_reviews : reviewed_by
    flood_events ||--o{ flood_detection_reviews : linked_evidence
    analysis_runs ||--o{ exposure_results : produces
    analysis_runs ||--o{ risk_assessments : produces
    analysis_runs ||--o{ area_statistics : produces
    analysis_runs ||--o{ inundation_hotspots : produces
    inundation_hotspots ||--o{ inundation_hotspot_evidence : supported_by
    flood_events ||--o{ inundation_hotspot_evidence : evidence
    inundation_hotspots ||--o{ inundation_hotspot_reviews : reviewed_by
    inundation_hotspots ||--o{ inundation_hotspot_areas : located_in
    administrative_areas ||--o{ inundation_hotspot_areas : contains
    administrative_areas ||--o{ exposure_results : summarized_by
    administrative_areas ||--o{ risk_assessments : assessed
```

---

## 3. Definisi Tabel

Notasi: **PK** primary key, **FK** foreign key, **UK** unique, **NN** not null, **IDX** index. Kolom audit standar (`created_at`, `updated_at`, `created_by`) tidak diulang kecuali relevan.

### 3.1 Identity & Audit (migrasi Phase 2)

#### `users`
| Kolom | Tipe | Constraint / catatan |
|---|---|---|
| id | uuid | PK |
| email | citext | NN, UK |
| full_name | text | NN |
| password_hash | text | NN (Argon2id) |
| is_active | boolean | NN, default `true` |
| last_login_at | timestamptz | |
| password_changed_at | timestamptz | |
| deactivated_at | timestamptz | Pengguna dinonaktifkan, tidak dihapus (jejak audit) |

#### `roles`
| Kolom | Tipe | Constraint |
|---|---|---|
| id | smallint | PK |
| code | text | NN, UK, CHECK in (`admin`,`analyst`,`operator`,`viewer`) — seed via migration |
| name, description | text | |

#### `user_roles`
`user_id` (FK users, PK), `role_id` (FK roles, PK), `granted_by` (FK users), `granted_at` timestamptz NN.

#### `user_sessions` *(tambahan, mendukung FR-01 "session dikelola secara aman")*
| Kolom | Tipe | Constraint |
|---|---|---|
| id | uuid | PK |
| user_id | uuid | FK users, NN, IDX |
| token_hash | text | NN, UK (SHA-256 token; token mentah hanya di cookie) |
| created_at, expires_at | timestamptz | NN |
| revoked_at | timestamptz | |
| ip_address | inet | |
| user_agent | text | |

#### `audit_logs` *(append-only)*
| Kolom | Tipe | Constraint |
|---|---|---|
| id | bigint identity | PK |
| occurred_at | timestamptz | NN, default `now()`, IDX (BRIN) |
| actor_user_id | uuid | FK users, nullable (aksi sistem) |
| action | text | NN — mis. `auth.login`, `user.role_granted`, `layer.published`, `detection.reviewed`, `dataset.archived` |
| entity_type | text | NN |
| entity_id | text | IDX (`entity_type`, `entity_id`) |
| request_id | text | |
| ip_address | inet | |
| details | jsonb | Ringkasan perubahan (before/after untuk field penting; tanpa secret) |

Trigger menolak `UPDATE`/`DELETE`; role `fip_app` hanya diberi `INSERT, SELECT`.

### 3.2 Region, Administrative & Reference Data (migrasi Phase 2)

#### `regions` *(tambahan — ADR-027)*
| Kolom | Tipe | Constraint / catatan |
|---|---|---|
| id | uuid | PK |
| code | text | NN, UK (mis. `karawang`) |
| name | text | NN (mis. "Kabupaten Karawang") |
| admin_aoi | geometry(MultiPolygon, 4326) | Batas wilayah administratif (diisi dari `administrative_areas` setelah import) |
| detection_aoi | geometry(MultiPolygon, 4326) | Wilayah deteksi (admin + buffer) |
| hydro_aoi | geometry(MultiPolygon, 4326) | Wilayah hidrologis (DAS Citarum + DAS lokal) |
| metric_epsg | integer | NN (Karawang: 32748) |
| timezone | text | NN (`Asia/Jakarta`) |
| default_view | geometry(Polygon, 4326) | Bbox tampilan awal |
| settings | jsonb | NN — parameter metode per wilayah (ambang deteksi, MMU, ambang frekuensi titik rawan, buffer, dll.) |
| is_active | boolean | NN |

#### `hydrological_units` *(tambahan — ADR-028)*
| Kolom | Tipe | Constraint / catatan |
|---|---|---|
| id | uuid | PK |
| region_id | uuid | FK NN |
| code | text | NN; UK (`region_id`, `code`) |
| name | text | NN (mis. "DAS Citarum", "Sub-DAS Cibeet") |
| level | text | NN, CHECK in (`basin`,`sub_basin`,`catchment`) |
| parent_id | uuid | FK hydrological_units |
| role | text | CHECK in (`upstream`,`reservoir_zone`,`downstream`,`local`) — dipakai untuk pengelompokan tampilan hujan |
| geom | geometry(MultiPolygon, 4326) | NN, GiST, CHECK `ST_IsValid` |
| area_m2 | double precision | Dihitung di CRS metrik wilayah |
| source_asset_id | uuid | FK data_assets NN |
| is_current | boolean | NN |

#### `administrative_areas`
| Kolom | Tipe | Constraint / catatan |
|---|---|---|
| id | uuid | PK |
| code | text | NN — kode wilayah resmi (Kemendagri/BPS) sesuai sumber; IDX |
| name | text | NN, IDX trigram (`pg_trgm`) untuk pencarian |
| level | text | NN, CHECK in (`province`,`regency`,`city`,`district`,`village`) — Karawang: kabupaten → kecamatan → desa/kelurahan |
| village_type | text | CHECK in (`desa`,`kelurahan`); wajib bila `level='village'` |
| region_id | uuid | FK regions NN |
| parent_id | uuid | FK administrative_areas (desa/kelurahan → kecamatan → kabupaten) |
| geom | geometry(MultiPolygon, 4326) | NN, GiST, CHECK `ST_IsValid` |
| geom_display | geometry(MultiPolygon, 4326) | Versi disederhanakan untuk tampilan web (dihitung saat import) |
| area_m2 | double precision | Dihitung di CRS metrik wilayah saat import |
| source_asset_id | uuid | FK data_assets, NN — jejak sumber (acceptance: "sumbernya tercatat") |
| valid_from | date | NN |
| valid_to | date | null = berlaku |
| is_current | boolean | NN, IDX parsial |
| attributes | jsonb | Atribut asli sumber |

UK: (`code`, `valid_from`). Pemekaran/perubahan batas → baris versi baru, baris lama `valid_to` diisi.

#### `rivers`
`id` uuid PK · `name` text · `river_class` text (mis. sungai utama/anak sungai sesuai sumber) · `geom` geometry(MultiLineString, 4326) NN GiST · `length_m` double · `source_asset_id` FK NN · `attributes` jsonb · `is_current` boolean.

#### `critical_facilities`
| Kolom | Tipe | Constraint |
|---|---|---|
| id | uuid | PK |
| name | text | |
| facility_type | text | NN, CHECK in (`school`,`hospital`,`puskesmas`,`clinic`,`fire_station`,`police`,`government_office`,`evacuation_site`,`other`) |
| geom | geometry(Point, 4326) | NN, GiST |
| admin_area_id | uuid | FK administrative_areas (desa/kelurahan; diisi via spatial join) |
| source_asset_id | uuid | FK NN |
| source_feature_id | text | ID di sumber (mis. OSM id atau `manual/<uuid>`) untuk deduplikasi; UK (`source_asset_id`, `source_feature_id`) |
| verification_status | text | CHECK in (`unverified`,`verified`) |
| attributes | jsonb | Metadata tambahan sumber & verifikasi manual (`manual_override`, `verification_note`, `verified_by`, `verified_at`, `deactivated_reason`) |
| is_current | boolean | NN, default `true` (*soft-delete* saat dinonaktifkan agar relasi historis terjaga) |

#### `buildings`
| Kolom | Tipe | Constraint |
|---|---|---|
| id | bigint identity | PK |
| geom | geometry(MultiPolygon, 4326) | NN, GiST |
| area_m2 | double precision | Dihitung di CRS metrik wilayah |
| building_type | text | Bila tersedia dari sumber |
| confidence | real | Bila sumber menyediakan (mis. dataset hasil ML) |
| admin_area_id | uuid | FK (desa/kelurahan), IDX |
| source_asset_id | uuid | FK NN, IDX |
| source_feature_id | text | UK (`source_asset_id`, `source_feature_id`) |

Disajikan sebagai MVT (ADR-009). Satu sumber = satu set baris; sumber berbeda tidak digabung otomatis tanpa aturan konflasi yang terdokumentasi.

#### `population_grids`
| Kolom | Tipe | Constraint |
|---|---|---|
| id | bigint identity | PK |
| geom | geometry(Polygon, 4326) | NN, GiST — sel grid tervektorisasi untuk AOI |
| population | double precision | NN — estimasi model sumber |
| reference_year | smallint | NN |
| cell_size_m | real | Resolusi nominal sumber |
| admin_area_id | uuid | FK, IDX |
| source_asset_id | uuid | FK NN — raster asli tetap disimpan sebagai COG |

Catatan: untuk Kabupaten Karawang, grid ±100 m menghasilkan jumlah sel dalam orde ratusan ribu — masih wajar disimpan sebagai vektor dengan GiST index agar overlay dapat dilakukan di SQL. Raster asli tetap di object storage.

#### `monitoring_stations` *(tambahan — dibutuhkan untuk data stasiun BMKG/AWLR/pasut)*
`id` uuid PK · `region_id` FK · `code` text UK · `name` text NN · `station_type` text CHECK in (`rain_gauge`,`water_level`,`discharge`,`reservoir`,`tide_gauge`,`weather`) · `operator` text (mis. BMKG, BBWS Citarum, PJT II) · `hydrological_unit_id` FK · `geom` geometry(Point, 4326) NN GiST · `elevation_m` real · `datum_note` text · `official_thresholds` jsonb (ambang status resmi **beserta penetapnya**, bila ada) · `active_from`, `active_to` date · `source_asset_id` FK · `attributes` jsonb.

### 3.3 Data Catalog & Processing (migrasi Phase 2)

#### `datasets`
| Kolom | Tipe | Constraint / catatan |
|---|---|---|
| id | uuid | PK |
| slug | text | NN, UK (mis. `srtm-gl1-003`, `chirps-v3-daily`, `bpbd-flood-events`) |
| name | text | NN |
| description | text | |
| provider | text | NN (mis. NASA/USGS, UCSB-CHC, BPBD Kabupaten Karawang) |
| source_type | text | NN, CHECK in (`gee_collection`,`file_delivery`,`external_api`,`open_data_download`,`field_survey`,`derived`,`notebook`,`demo`) — `notebook` = hasil pemrosesan Colab yang diimpor dengan manifest (ADR-033) |
| source_reference | text | ID koleksi GEE / URL / nomor surat |
| source_url | text | |
| data_type | text | NN, CHECK in (`raster`,`vector`,`tabular`,`timeseries`) |
| data_origin | text | NN, CHECK (6 nilai ADR-010) |
| layer_group | text | CHECK (9 grup, lihat §4) |
| spatial_coverage | geometry(Polygon, 4326) | GiST |
| spatial_resolution_m | real | Resolusi nominal |
| resolution_note | text | Mis. "0,05° (±5,5 km); tidak merepresentasikan variasi antar-desa" |
| temporal_resolution | text | Mis. `30min`, `daily`, `static`, `event` |
| temporal_coverage_start, temporal_coverage_end | timestamptz | |
| native_crs | text | |
| units | text | Mis. `mm/day`, `m`, `dB` |
| license | text | NN — "Belum diverifikasi" diperbolehkan, tidak boleh kosong |
| license_url, citation, usage_terms | text | |
| limitations | text | Keterbatasan resolusi/akurasi |
| status | text | NN, CHECK in (`draft`,`processing`,`available`,`stale`,`failed`,`archived`) — FR-04 |
| quality_status | text | NN, CHECK in (`unchecked`,`passed`,`warning`,`failed`) |
| visibility | text | NN, CHECK in (`internal`,`public`), default `internal` |
| expected_update_interval | interval | Untuk deteksi `stale` (null = statis) |
| last_acquired_at, last_processed_at | timestamptz | Ditampilkan sebagai "terakhir diperbarui" |
| is_demo | boolean | NN, default false; CHECK (`is_demo = (data_origin = 'demo')`) |

#### `data_assets`
| Kolom | Tipe | Constraint / catatan |
|---|---|---|
| id | uuid | PK |
| dataset_id | uuid | FK datasets NN, IDX |
| version | integer | NN; UK (`dataset_id`, `asset_key`, `version`) |
| asset_key | text | NN — identitas logis dalam dataset (mis. `2026-01-15`, `karawang_detection_aoi`, `s1_<scene_id>`, `run_<id>_t012`) |
| time_index | integer | Urutan frame untuk asset temporal/animasi (3D Viewer, ADR-030) |
| asset_type | text | NN, CHECK in (`cog`,`geojson`,`geoparquet`,`geopackage`,`shapefile_zip`,`csv`,`pdf`,`image`,`gee_reference`) |
| storage_uri | text | NN (kecuali `gee_reference`) |
| checksum_sha256 | text | |
| size_bytes | bigint | |
| crs_epsg | integer | CRS asset tersimpan |
| source_crs | text | CRS asli sebelum reproyeksi |
| bbox | geometry(Polygon, 4326) | GiST |
| resolution_m | real | |
| acquisition_start, acquisition_end | timestamptz | Periode data |
| acquired_at | timestamptz | Waktu data diperoleh sistem |
| processed_at | timestamptz | |
| produced_by_job_id | uuid | FK processing_jobs |
| parameters | jsonb | Parameter pembuatan |
| raster_metadata | jsonb | dtype, nodata, band, statistik, overview |
| status | text | NN, CHECK in (`processing`,`available`,`failed`,`superseded`,`archived`) |
| is_current | boolean | NN; UK parsial (`dataset_id`, `asset_key`) WHERE `is_current` |
| superseded_by_id | uuid | FK data_assets |

#### `map_layers`
| Kolom | Tipe | Constraint / catatan |
|---|---|---|
| id | uuid | PK |
| slug | text | NN, UK |
| name | text | NN |
| group_code | text | NN, CHECK (9 grup, lihat §4) |
| dataset_id | uuid | FK datasets NN |
| layer_type | text | NN, CHECK in (`geojson`,`vector_tiles`,`raster_tiles`,`gee_tiles`) |
| source_config | jsonb | NN — endpoint/parameter sumber (tanpa secret) |
| style | jsonb | NN — paint/layout MapLibre atau colormap/rescale TiTiler |
| legend | jsonb | NN — item legenda + satuan |
| is_temporal | boolean | NN |
| temporal_config | jsonb | Mis. langkah waktu, rentang default |
| default_visible | boolean | |
| default_opacity | real | CHECK 0–1 |
| min_zoom, max_zoom | real | |
| sort_order | integer | |
| status | text | NN, sama dengan status dataset |
| visibility | text | NN, `internal`/`public` |
| published_at, published_by | timestamptz, uuid | Hanya boleh diisi bila `status='available'` (CHECK + validasi service) |

Endpoint `/layers` hanya mengembalikan layer `available` (dan `stale` dengan peringatan) yang sesuai visibilitas peran pengguna; layer `failed`/`draft` hanya terlihat oleh analyst/admin di Data Management (FR-04).

#### `processing_jobs`
| Kolom | Tipe | Constraint / catatan |
|---|---|---|
| id | uuid | PK |
| job_type | text | NN, CHECK (mis. `vector_import`,`external_import`,`dem_ingest`,`terrain_derivatives`,`rainfall_ingest`,`s1_scene_catalog`,`s1_scene_export`,`s1_flood_detection`,`exposure_analysis`,`risk_assessment`,`quality_check`,`freshness_check`) |
| status | text | NN, CHECK in (`queued`,`running`,`completed`,`failed`,`cancelled`) — FR-13 |
| idempotency_key | text | NN; UK parsial WHERE `status IN ('queued','running','completed')` |
| parameters | jsonb | NN (ternormalisasi) |
| requested_by | uuid | FK users (null = scheduler) |
| queued_at, started_at, finished_at | timestamptz | |
| attempt, max_attempts | smallint | |
| progress | real | 0–100 |
| celery_task_id | text | |
| error_code, error_message | text | |
| result_summary | jsonb | Ringkasan output (ID asset/run yang dihasilkan) |
| parent_job_id | uuid | FK processing_jobs (pipeline bertahap) |

IDX: (`status`, `queued_at`), (`job_type`, `created_at`).

#### `processing_logs`
`id` bigint identity PK · `job_id` uuid FK NN · `logged_at` timestamptz NN · `level` text CHECK in (`debug`,`info`,`warning`,`error`) · `step` text · `message` text NN · `context` jsonb. IDX (`job_id`, `logged_at`).

#### `data_quality_checks`
| Kolom | Tipe | Constraint |
|---|---|---|
| id | uuid | PK |
| dataset_id | uuid | FK NN |
| asset_id | uuid | FK (nullable untuk cek tingkat dataset, mis. freshness) |
| job_id | uuid | FK |
| check_type | text | NN, CHECK in (`null_values`,`duplicates`,`geometry_validity`,`crs`,`extent`,`date_range`,`attribute_consistency`,`nodata_ratio`,`cog_validity`,`freshness`,`value_range`) — FR-15 |
| result | text | NN, CHECK in (`passed`,`warning`,`failed`) |
| metric_value | double precision | |
| threshold | text | |
| details | jsonb | Mis. daftar ID fitur invalid, perbaikan yang dilakukan |
| checked_at | timestamptz | NN |

#### `methodologies` *(tambahan — memenuhi FR-10 "menyimpan versi metodologi" dan FR-09 "metode overlay")*
| Kolom | Tipe | Constraint |
|---|---|---|
| id | uuid | PK |
| code | text | NN (mis. `s1_change_detection`, `terrain_basic`, `building_exposure`, `risk_index`) |
| version | text | NN (semver); UK (`code`,`version`) |
| name, description | text | |
| doc_path | text | Rujukan dokumen di `docs/methodology/` |
| parameters_schema | jsonb | JSON Schema parameter |
| default_parameters | jsonb | |
| limitations | text | NN |
| status | text | CHECK in (`draft`,`active`,`deprecated`) |
| validation_status | text | CHECK in (`unvalidated`,`partially_validated`,`validated`) |
| validation_summary | jsonb | Metrik & data validasi bila ada |

#### `analysis_runs`
| Kolom | Tipe | Constraint |
|---|---|---|
| id | uuid | PK |
| analysis_type | text | NN, CHECK in (`terrain`,`hand`,`rainfall_aggregation`,`flood_detection`,`inundation_frequency`,`inundation_hotspots`,`exposure`,`risk_assessment`,`hand_scenario`) |
| region_id | uuid | FK regions NN |
| methodology_id | uuid | FK NN |
| job_id | uuid | FK processing_jobs |
| parameters | jsonb | NN |
| aoi | geometry(MultiPolygon, 4326) | |
| period_start, period_end | timestamptz | |
| status | text | CHECK in (`running`,`completed`,`failed`,`archived`) |
| data_origin | text | NN (`processed` / `modeled`) |
| validation_status | text | NN, default `unvalidated` |
| summary | jsonb | |
| limitations | text | NN |

#### `analysis_run_inputs` *(tambahan — lineage)*
`analysis_run_id` FK (PK) · `asset_id` FK data_assets (PK) · `input_role` text NN (mis. `dem`, `pre_image`, `post_image`, `hazard_layer`, `buildings`, `population`, `facilities`, `permanent_water_mask`).

#### `area_statistics` *(tambahan — ringkasan per wilayah yang generik)*
`id` bigint identity PK · `analysis_run_id` FK NN · `admin_area_id` FK NN · `metric` text NN (mis. `elevation_mean_m`, `elevation_min_m`, `slope_mean_deg`, `low_lying_area_ratio`) · `value` double · `unit` text · `valid_pixel_ratio` real. UK (`analysis_run_id`,`admin_area_id`,`metric`).
Dipakai untuk ringkasan topografi per wilayah (FR-06) tanpa membuat tabel baru untuk setiap metrik.

### 3.4 Monitoring & Event (migrasi Phase 3–4)

#### `rainfall_observations`
| Kolom | Tipe | Constraint / catatan |
|---|---|---|
| id | bigint identity | PK |
| dataset_id | uuid | FK NN |
| asset_id | uuid | FK (raster asal untuk estimasi satelit) |
| observation_kind | text | NN, CHECK in (`station`,`grid_zonal`) |
| station_id | uuid | FK monitoring_stations (wajib bila `station`) |
| admin_area_id | uuid | FK — zonal per kecamatan/desa |
| hydrological_unit_id | uuid | FK — zonal per DAS/sub-DAS |
| period_start, period_end | timestamptz | NN; BRIN pada `period_start` |
| aggregation | text | NN, CHECK in (`30min`,`hourly`,`daily`) — agregat 3/7/30 hari dihitung via query/materialized view |
| aggregation_tz | text | NN — zona waktu batas hari (mis. `UTC` untuk produk harian CHIRPS, `Asia/Jakarta` untuk agregasi IMERG) |
| statistic | text | NN, CHECK in (`value`,`mean`,`max`,`min`) |
| value_mm | double precision | NN, CHECK ≥ 0 |
| valid_pixel_ratio | real | Proporsi piksel valid dalam wilayah |
| data_origin | text | NN (`observed` / `satellite_estimate`) |
| quality_flag | text | CHECK in (`ok`,`suspect`,`missing_filled`,`provisional`) |

UK: (`dataset_id`, `observation_kind`, `coalesce(station_id, admin_area_id, hydrological_unit_id)`, `period_start`, `aggregation`, `statistic`) — mencegah duplikasi saat retry.
CHECK konsistensi: `station` ⇒ `station_id` NOT NULL; `grid_zonal` ⇒ tepat satu dari `admin_area_id` / `hydrological_unit_id` terisi.

#### `satellite_scenes` *(tambahan — katalog akuisisi Sentinel-1/2 untuk AOI)*
`id` uuid PK · `platform` text (mis. `sentinel-1a`, `sentinel-1c`) · `collection` text (mis. `COPERNICUS/S1_GRD`) · `scene_id` text UK · `acquired_at` timestamptz NN IDX · `orbit_direction` text CHECK in (`ASCENDING`,`DESCENDING`) · `relative_orbit` integer · `instrument_mode` text · `polarizations` text[] · `footprint` geometry(Polygon, 4326) GiST · `aoi_coverage_ratio` real · `export_asset_id` FK data_assets (bila sudah diekspor ke COG) · `properties` jsonb.

#### `flood_events`
| Kolom | Tipe | Constraint / catatan |
|---|---|---|
| id | uuid | PK |
| title | text | NN |
| event_start | timestamptz | NN, IDX |
| event_end | timestamptz | CHECK ≥ `event_start` |
| time_precision | text | CHECK in (`exact`,`date`,`month`) — banyak laporan hanya menyebut tanggal |
| geom | geometry(Geometry, 4326) | NN, GiST; CHECK `GeometryType` in (POINT, MULTIPOINT, LINESTRING, MULTILINESTRING, POLYGON, MULTIPOLYGON) — FR-08 |
| location_precision | text | NN, CHECK in (`exact`,`approximate`,`street`,`village`,`district`) — laporan tingkat desa tidak boleh tampil seolah titik presisi |
| location_description | text | |
| description | text | |
| source_type | text | NN, CHECK in (`bpbd`,`bnpb`,`pemda`,`field_survey`,`news_media`,`community`,`other`) |
| region_id | uuid | FK regions NN |
| source_reference | text | NN — nomor laporan / judul berita / nama dokumen |
| source_url | text | |
| reported_at | timestamptz | |
| reported_depth_cm | real | Hanya bila disebut sumber; label "dilaporkan" |
| reported_impacts | jsonb | Angka dampak **sebagaimana dilaporkan sumber** (bukan estimasi sistem) |
| verification_status | text | NN, CHECK in (`unverified`,`under_review`,`verified`,`rejected`), default `unverified` |
| verified_by | uuid | FK users |
| verified_at | timestamptz | |
| verification_note | text | |
| data_origin | text | NN, default `reported` |
| import_asset_id | uuid | FK data_assets (bila berasal dari file import) |
| is_demo | boolean | NN default false |

#### `flood_event_areas`
`flood_event_id` FK (PK) · `admin_area_id` FK (PK) · `relation` text CHECK in (`intersects`,`reported`) — diisi otomatis via spatial join dan/atau dari sumber. Memungkinkan filter kecamatan/kelurahan untuk geometri garis/poligon yang melintasi beberapa wilayah.

#### `flood_event_evidence`
`id` uuid PK · `flood_event_id` FK NN · `evidence_type` text CHECK in (`photo`,`document`,`link`,`report`,`video`) · `storage_uri` text · `url` text · `caption` text · `captured_at` timestamptz · `uploaded_by` FK users. CHECK salah satu `storage_uri`/`url` terisi.

#### `flood_detections`
Granularitas: **satu baris per poligon kandidat**, agar setiap kandidat dapat direview terpisah.

| Kolom | Tipe | Constraint / catatan |
|---|---|---|
| id | uuid | PK |
| analysis_run_id | uuid | FK NN (metadata metode, parameter, citra pre/post via lineage) |
| post_scene_id | uuid | FK satellite_scenes NN |
| pre_scene_ids | uuid[] | NN — referensi citra pembanding |
| detection_date | timestamptz | NN, IDX — waktu akuisisi citra sesudah |
| geom | geometry(MultiPolygon, 4326) | NN, GiST |
| area_m2 | double precision | NN (CRS metrik wilayah) |
| mean_change_db | real | Rata-rata perubahan backscatter |
| confidence_class | text | CHECK in (`low`,`medium`,`high`) — berdasarkan aturan terdokumentasi di metodologi, bukan probabilitas tervalidasi |
| flags | text[] | Mis. `urban_area`, `cropland_seasonal_flooding_possible`, `aquaculture`, `near_permanent_water`, `steep_slope_masked`, `small_area` |
| mask_asset_id | uuid | FK data_assets (COG mask) |
| status | text | NN, CHECK in (`satellite_detected`,`under_review`,`verified`,`rejected`,`unknown`) — FR-07 |
| status_changed_at | timestamptz | |

#### `flood_detection_reviews` *(append-only)*
`id` uuid PK · `flood_detection_id` FK NN IDX · `reviewer_id` FK users NN · `from_status`, `to_status` text NN · `reason` text NN · `linked_flood_event_id` FK flood_events · `evidence` jsonb (rujukan foto/dokumen/citra optik) · `reviewed_at` timestamptz NN.
Perubahan `flood_detections.status` hanya dilakukan oleh service review dalam transaksi yang sama dengan insert review + audit log.

#### `water_level_observations` *(dimajukan ke Phase 4, dimigrasi saat data D-11 tersedia)*
`id` bigint identity PK · `station_id` FK NN · `dataset_id` FK NN · `observed_at` timestamptz NN (BRIN) · `value_m` double NN · `datum_note` text · `official_status` text (status siaga **sebagaimana ditetapkan sumber**, bila ada) · `quality_flag` text · `data_origin` text NN default `observed`. UK (`station_id`, `observed_at`, `dataset_id`).

#### `reservoir_observations` *(baru — Phase 4, kondisional data D-11)*
`id` bigint identity PK · `station_id` FK NN (stasiun bertipe `reservoir`) · `dataset_id` FK NN · `observed_at` timestamptz NN · `water_elevation_m` double · `storage_mcm` double · `inflow_m3s` double · `outflow_m3s` double · `official_status` text · `quality_flag` text · `data_origin` NN default `observed`. UK (`station_id`, `observed_at`, `dataset_id`).

### 3.4b Titik Rawan Genangan (migrasi Phase 4 — Addendum FR-16, ADR-029)

#### `inundation_hotspots`
| Kolom | Tipe | Constraint / catatan |
|---|---|---|
| id | uuid | PK |
| region_id | uuid | FK NN |
| analysis_run_id | uuid | FK NN (metode, parameter, periode arsip, raster frekuensi via lineage) |
| geom | geometry(MultiPolygon, 4326) | NN, GiST |
| centroid | geometry(Point, 4326) | NN, GiST — ditampilkan sebagai "titik" pada zoom jauh |
| area_m2 | double precision | NN (CRS metrik wilayah) |
| evidence_class | text | NN, CHECK in (`confirmed`,`satellite_indicated`,`reported`,`topographic_potential`) |
| observation_count | integer | Jumlah akuisisi Sentinel-1 valid di periode arsip |
| detection_count | integer | Jumlah akuisisi dengan deteksi anomali |
| frequency_ratio | real | `detection_count / observation_count` (statistik deskriptif, **bukan probabilitas**) |
| first_detected_at, last_detected_at | timestamptz | |
| reported_event_count | integer | Jumlah kejadian tertaut |
| land_context | text | NN, CHECK in (`settlement`,`cropland`,`aquaculture`,`mixed`,`other`) |
| physical_indicators | jsonb | HAND rata-rata, elevasi relatif, jarak ke sungai |
| flags | text[] | Mis. `cropland_seasonal_flooding_possible`, `urban_low_reliability`, `few_observations` |
| explanation | text | NN — alasan klasifikasi dalam bahasa yang dapat dibaca pengguna |
| review_status | text | NN, CHECK in (`unreviewed`,`under_review`,`confirmed`,`rejected`), default `unreviewed` |
| is_current | boolean | NN — run baru menggantikan, run lama tidak dihapus |

#### `inundation_hotspot_areas`
`hotspot_id` FK (PK) · `admin_area_id` FK (PK) · `overlap_m2` double. Mendukung filter dan peringkat per kecamatan/desa.

#### `inundation_hotspot_evidence`
`id` uuid PK · `hotspot_id` FK NN · `evidence_type` text CHECK in (`flood_event`,`flood_detection`,`field_photo`,`document`) · `flood_event_id` FK · `flood_detection_id` FK · `note` text · `linked_by` FK users (null = otomatis) · `linked_at` timestamptz.

#### `inundation_hotspot_reviews` *(append-only)*
`id` uuid PK · `hotspot_id` FK NN · `reviewer_id` FK NN · `from_status`, `to_status` text NN · `reason` text NN · `reviewed_at` timestamptz NN.

### 3.5 Analysis (migrasi Phase 4)

#### `exposure_results`
| Kolom | Tipe | Constraint / catatan |
|---|---|---|
| id | uuid | PK |
| analysis_run_id | uuid | FK NN |
| admin_area_id | uuid | FK (null = total AOI) |
| hazard_basis | text | NN, CHECK in (`inundation_hotspots`,`detection_verified`,`detection_candidates`,`flood_event_polygons`,`susceptibility_class`) — default `inundation_hotspots` |
| exposure_type | text | NN, CHECK in (`buildings`,`building_area`,`population`,`facilities`,`road_length`) — sawah tidak termasuk MVP |
| facility_type | text | Untuk `facilities` |
| value | double precision | NN |
| unit | text | NN (`count`, `m2`, `m`, `persons_estimated`) |
| total_in_area | double precision | Pembanding (mis. total bangunan di desa) |
| uncertainty | jsonb | Mis. rentang, catatan resolusi |
| validation_status | text | NN default `unvalidated` |

UK: (`analysis_run_id`, `admin_area_id`, `hazard_basis`, `exposure_type`, `facility_type`).
Detail fasilitas yang terpapar disimpan di `exposure_features` (`analysis_run_id`, `feature_table`, `feature_id`) agar dapat ditampilkan sebagai daftar.

#### `risk_assessments`
| Kolom | Tipe | Constraint / catatan |
|---|---|---|
| id | uuid | PK |
| analysis_run_id | uuid | FK NN (metodologi + versi + bobot) |
| admin_area_id | uuid | FK NN — unit analisis awal: desa/kelurahan |
| hazard_score, exposure_score, vulnerability_score | real | 0–1, nullable bila komponen tidak tersedia |
| risk_score | real | 0–1 |
| risk_class | text | CHECK in (`very_low`,`low`,`moderate`,`high`,`very_high`) |
| components | jsonb | NN — per indikator: nilai mentah, nilai ternormalisasi, bobot, asset sumber |
| missing_components | text[] | NN — komponen yang tidak tersedia (mis. `vulnerability`) |
| explanation | text | Alasan klasifikasi yang dapat dibaca pengguna |

UK: (`analysis_run_id`, `admin_area_id`).

### 3.6 Forecasting & Warning (didesain sekarang, **migrasi ditunda ke Phase 5**)

| Tabel | Kolom kunci |
|---|---|
| `discharge_observations` | id bigint, station_id FK, observed_at, value_m3s, method (rating curve/pengukuran), quality_flag, dataset_id |
| `model_runs` | id, model_type CHECK (`hec_hms`,`hec_ras_2d`,`swmm`,`other`), model_version, scenario jsonb, parameters jsonb, assumptions text, simulation_start/end, forecast_issued_at, horizon, calibration_status, validation_metrics jsonb, uncertainty jsonb, output asset refs, `is_operational` boolean default false + CHECK (`is_operational` ⇒ `validation_status='validated'`) |
| `warnings` | id, status CHECK (`draft`,`candidate`,`under_review`,`approved`,`published`,`expired`,`cancelled`), urgency, area geom/admin areas, valid_from/valid_to, reason, source refs (model_run/rule), created_by |
| `warning_approvals` | id, warning_id, approver_id, decision, note, decided_at |
| `warning_history` | id, warning_id, from_status, to_status, actor_id, reason, changed_at (append-only) |

Alasan penundaan: menghindari skema mati sebelum data observasi, metode, dan mekanisme otorisasi tersedia (PRD FR-11/FR-12). Desain tetap dicantumkan agar tidak ada keputusan di fase awal yang menghalanginya.

---

## 4. Enumerasi Bersama

| Domain | Nilai | Sumber |
|---|---|---|
| Grup layer | `administrative`, `rivers_hydrology`, `elevation_terrain`, `rainfall`, `satellite_imagery`, `flood_events_detection`, `inundation_hotspots`, `buildings_population`, `risk_exposure` | PRD FR-03 + Addendum 01 |
| Kelas bukti titik rawan | `confirmed`, `satellite_indicated`, `reported`, `topographic_potential` | Addendum FR-16 |
| Review titik rawan | `unreviewed`, `under_review`, `confirmed`, `rejected` | Addendum FR-16 |
| Konteks lahan | `settlement`, `cropland`, `aquaculture`, `mixed`, `other` | Addendum §C |
| Status dataset/layer | `draft`, `processing`, `available`, `stale`, `failed`, `archived` | PRD FR-04 |
| Status job | `queued`, `running`, `completed`, `failed`, `cancelled` | PRD FR-13 |
| Status deteksi | `satellite_detected`, `under_review`, `verified`, `rejected`, `unknown` | PRD FR-07 |
| Verifikasi kejadian | `unverified`, `under_review`, `verified`, `rejected` | PRD FR-08 (ditetapkan di sini) |
| Status peringatan | `draft`, `candidate`, `under_review`, `approved`, `published`, `expired`, `cancelled` | PRD FR-12 |
| Asal data | `observed`, `reported`, `satellite_estimate`, `processed`, `modeled`, `demo` | ADR-010 |
| Hasil QA | `passed`, `warning`, `failed` | FR-15 |
| Validasi analisis | `unvalidated`, `partially_validated`, `validated` | FR-10/FR-11 |

---

## 5. Strategi Indeks dan Performa

- GiST pada semua kolom geometri; `ANALYZE` setelah import besar.
- BRIN pada kolom waktu tabel append-only (`audit_logs.occurred_at`, `rainfall_observations.period_start`, `processing_logs.logged_at`).
- B-tree komposit untuk filter umum: `flood_events(verification_status, event_start)`, `flood_detections(status, detection_date)`, `processing_jobs(status, queued_at)`.
- Trigram index pada `administrative_areas.name` untuk pencarian wilayah.
- Overlay exposure dilakukan di worker dengan `ST_Intersects` (memanfaatkan GiST) lalu `ST_Area(ST_Transform(ST_Intersection(...), <metric_epsg wilayah>))` hanya untuk pasangan yang beririsan.
- Agregasi hujan bergulir (3/7/30 hari) dihitung dengan window function atau materialized view `mv_rainfall_daily_area` yang di-refresh setelah ingest.
- Partisi tabel **tidak** diperlukan pada MVP (volume untuk satu kota kecil); dievaluasi ulang bila data stasiun resolusi tinggi atau multi-kota ditambahkan.

---

## 6. Migration Strategy

- Alembic dengan konvensi penamaan constraint (`ix_`, `uq_`, `ck_`, `fk_`, `pk_`) agar autogenerate stabil.
- Filter `include_object` untuk mengabaikan tabel internal PostGIS (`spatial_ref_sys`, skema `tiger`/`topology` bila ada).
- Migration awal (Phase 0): hanya ekstensi + fungsi trigger `set_updated_at`.
- Setiap migration memiliki `downgrade` dan diuji `upgrade head → downgrade base → upgrade head` di CI pada database uji.
- Data seed wajib (role, metodologi awal) masuk migration; **demo data tidak pernah masuk migration** — dimuat lewat perintah CLI terpisah yang menolak berjalan bila `ALLOW_DEMO_DATA=false`.
- Admin pertama dibuat melalui CLI (`python -m app.cli bootstrap-admin`), bukan kredensial default di kode.

---

## 7. Role Database & Keamanan

| Role | Hak |
|---|---|
| `fip_owner` | Pemilik skema (hanya dipakai administrator DB) |
| `fip_migrator` | DDL untuk Alembic |
| `fip_app` | `SELECT, INSERT, UPDATE, DELETE` pada tabel aplikasi; `INSERT, SELECT` saja pada `audit_logs`, `processing_logs`, `flood_detection_reviews` |
| `fip_tiler` | `SELECT` pada `map_layers`, `data_assets` saja |
| `fip_readonly` | Opsional, analitik/BI |

---

## 8. Backup & Retensi (draft — menunggu keputusan PRD §15 butir 8)

- `pg_dump -Fc` harian ke object storage terpisah dari storage aplikasi; usulan awal retensi 7 harian + 4 mingguan + 3 bulanan.
- Uji restore terjadwal ke database sementara + pengecekan jumlah baris tabel kunci dan `postgis_full_version()` (acceptance criteria MVP).
- Object storage COG: versi immutable; kebijakan lifecycle untuk asset `superseded` ditentukan setelah kebutuhan retensi disepakati.

---

## 9. Hal Terbuka

1. Sumber kode wilayah resmi (Kemendagri vs BPS) yang akan dipakai sebagai `administrative_areas.code`.
2. Unit analisis risiko: desa (usulan awal) atau grid (mis. 100 m) — bergantung pada kualitas data.
2b. Sumber resmi batas DAS/sub-DAS Citarum (KLHK/BPDAS vs BBWS) dan DAS lokal yang disertakan.
3. Kebutuhan memisahkan role *Decision Maker* dari `viewer`.
4. Kebijakan retensi audit log dan backup.
