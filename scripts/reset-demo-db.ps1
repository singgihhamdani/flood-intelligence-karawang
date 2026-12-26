<#
.SYNOPSIS
    Reset the local prototype demo database (PROTOTYPE_PLAN.md sec.6 P5).

.DESCRIPTION
    Supports two modes:
      - Soft (default, ~5s): Clears hotspot reviews, manual/imported flood events,
        E2 evidence links, audit logs, and login sessions; restores modified hotspots
        back to unreviewed/E1 baseline and keeps all 10 imported datasets intact
        (ideal before/after a live demo or Playwright smoke run).
      - Full (~6-10 min): Truncates all volatile tables (keeping seeded roles,
        regions, methodologies, and alembic_version), ensures the 3 local demo CLI
        accounts, replays all 10 manifests from data/inbox/, and recomputes exposure.

    NEVER run this script against a production database.

.PARAMETER Mode
    Reset mode: Soft (default) or Full.

.PARAMETER DryRun
    Print planned steps without modifying the database or running imports.

.PARAMETER SkipConfirm
    Skip interactive confirmation prompt (useful for automated scripts).

.PARAMETER SkipUsers
    Do not recreate or wipe the 3 local demo CLI accounts.

.EXAMPLE
    .\scripts\reset-demo-db.ps1 -Mode Soft -DryRun

.EXAMPLE
    .\scripts\reset-demo-db.ps1 -Mode Soft -SkipConfirm

.EXAMPLE
    .\scripts\reset-demo-db.ps1 -Mode Full
#>
[CmdletBinding()]
param(
    [ValidateSet("Soft", "Full")]
    [string]$Mode = "Soft",
    [switch]$DryRun,
    [switch]$SkipConfirm,
    [switch]$SkipUsers
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Stopwatch = [System.Diagnostics.Stopwatch]::StartNew()

function Read-DotEnv {
    param([string]$Path)
    $values = @{}
    if (-not (Test-Path $Path)) {
        return $values
    }
    foreach ($line in Get-Content -Path $Path) {
        $trimmed = $line.Trim()
        if (-not $trimmed -or $trimmed.StartsWith("#")) {
            continue
        }
        $idx = $trimmed.IndexOf("=")
        if ($idx -lt 1) {
            continue
        }
        $key = $trimmed.Substring(0, $idx).Trim()
        $val = $trimmed.Substring($idx + 1).Trim()
        $values[$key] = $val
    }
    return $values
}

function Invoke-ComposeStep {
    param(
        [Parameter(Mandatory = $true)][string]$Title,
        [Parameter(Mandatory = $true)][string[]]$ComposeArgs,
        [string]$StdinText = $null
    )

    Write-Host ""
    Write-Host "==> $Title" -ForegroundColor Cyan
    if ($DryRun) {
        $preview = "docker compose " + ($ComposeArgs -join " ")
        Write-Host "    [DRY-RUN] $preview" -ForegroundColor Yellow
        return
    }

    $global:LASTEXITCODE = 0
    if ($null -ne $StdinText) {
        $StdinText | & docker compose @ComposeArgs
    }
    else {
        & docker compose @ComposeArgs
    }

    if ($LASTEXITCODE -ne 0) {
        throw "Step failed (exit code $LASTEXITCODE): $Title"
    }
    Write-Host "[PASS] $Title" -ForegroundColor Green
}

$dotEnv = Read-DotEnv -Path (Join-Path $RepoRoot ".env")
$pgUser = if ($dotEnv.ContainsKey("POSTGRES_USER")) { $dotEnv["POSTGRES_USER"] } else { "postgres" }
$pgDb = if ($dotEnv.ContainsKey("POSTGRES_DB")) { $dotEnv["POSTGRES_DB"] } else { "fip" }
$appEnv = if ($dotEnv.ContainsKey("APP_ENV")) { $dotEnv["APP_ENV"] } else { "local" }

if ($appEnv -notin @("local", "development", "test")) {
    throw "Refusing to reset database when APP_ENV='$appEnv'. Allowed only in local/development/test."
}

# Local prototype demo defaults only; override via DEMO_*_PASSWORD env vars if desired.
$adminPw = if ($env:DEMO_ADMIN_PASSWORD) { $env:DEMO_ADMIN_PASSWORD } else { "KarawangAdmin#2026" }
$analystPw = if ($env:DEMO_ANALYST_PASSWORD) { $env:DEMO_ANALYST_PASSWORD } else { "KarawangAnalyst#2026" }
$viewerPw = if ($env:DEMO_VIEWER_PASSWORD) { $env:DEMO_VIEWER_PASSWORD } else { "KarawangViewer#2026" }

$FullManifests = @(
    @{ Name = "PD-01 Admin Boundaries"; RelPath = "data\inbox\pd01_hdx_boundaries\manifest.json"; Args = @("import-vector", "--target", "admin", "--manifest", "/data/inbox/pd01_hdx_boundaries/manifest.json", "--force") },
    @{ Name = "PD-09 OSM Rivers"; RelPath = "data\inbox\pd09_osm_rivers\manifest.json"; Args = @("import-vector", "--target", "rivers", "--manifest", "/data/inbox/pd09_osm_rivers/manifest.json", "--force") },
    @{ Name = "PD-10 OSM Facilities"; RelPath = "data\inbox\pd10_osm_facilities\manifest.json"; Args = @("import-vector", "--target", "facilities", "--manifest", "/data/inbox/pd10_osm_facilities/manifest.json", "--force") },
    @{ Name = "N0 AOI"; RelPath = "data\inbox\fip_n0_aoi\manifest.json"; Args = @("import-external", "--manifest", "/data/inbox/fip_n0_aoi/manifest.json", "--force") },
    @{ Name = "N1 Hydrological Units (PD-02)"; RelPath = "data\inbox\fip_n1_hydro_units\manifest.json"; Args = @("import-external", "--manifest", "/data/inbox/fip_n1_hydro_units/manifest.json", "--force") },
    @{ Name = "N2 DEM & Terrain (PD-03/04)"; RelPath = "data\inbox\fip_n2_dem_terrain\manifest.json"; Args = @("import-external", "--manifest", "/data/inbox/fip_n2_dem_terrain/manifest.json", "--force") },
    @{ Name = "N3 CHIRPS Rainfall (PD-05)"; RelPath = "data\inbox\fip_n3_rainfall_chirps\manifest.json"; Args = @("import-rainfall", "--manifest", "/data/inbox/fip_n3_rainfall_chirps/manifest.json", "--force") },
    @{ Name = "N4 Sentinel-1 Archive (PD-06/07)"; RelPath = "data\inbox\fip_n4_s1_archive\manifest.json"; Args = @("import-external", "--manifest", "/data/inbox/fip_n4_s1_archive/manifest.json", "--force") },
    @{ Name = "N5 Hotspot Polygons (PD-08)"; RelPath = "data\inbox\fip_n5_hotspots\manifest.json"; Args = @("import-hotspots", "--manifest", "/data/inbox/fip_n5_hotspots/manifest.json", "--force") },
    @{ Name = "N6 Exposure Inputs (PD-11/12)"; RelPath = "data\inbox\fip_n6_exposure_inputs\manifest.json"; Args = @("import-exposure-inputs", "--manifest", "/data/inbox/fip_n6_exposure_inputs/manifest.json", "--force") }
)

Write-Host "Flood Intelligence Platform - Reset Demo DB" -ForegroundColor White
Write-Host "  Mode     : $Mode"
Write-Host "  Database : $pgDb (user: $pgUser, APP_ENV: $appEnv)"
Write-Host "  DryRun   : $DryRun"

if ($Mode -eq "Full") {
    $missing = @()
    foreach ($item in $FullManifests) {
        $fullPath = Join-Path $RepoRoot $item.RelPath
        if (-not (Test-Path $fullPath)) {
            $missing += $item.RelPath
        }
    }
    if ($missing.Count -gt 0) {
        throw ("Missing required manifests for Full reset:`n  - " + ($missing -join "`n  - "))
    }
    Write-Host "  Manifests: $($FullManifests.Count)/$($FullManifests.Count) found under data\inbox\" -ForegroundColor Green
}

if (-not $DryRun -and -not $SkipConfirm) {
    $warningText = if ($Mode -eq "Full") {
        "PERINGATAN: Mode Full akan mengosongkan SEMUA data & mengimpor ulang 10 manifest (~6-10 menit). Lanjut? (y/N)"
    }
    else {
        "Mode Soft akan menghapus review, kejadian banjir uji coba, audit log, dan sesi login. Lanjut? (y/N)"
    }
    $reply = Read-Host -Prompt $warningText
    if ($reply -notin @("y", "Y", "yes", "YES")) {
        Write-Host "Dibatalkan oleh pengguna." -ForegroundColor Yellow
        exit 0
    }
}

Push-Location $RepoRoot
try {
    if (-not $DryRun) {
        $global:LASTEXITCODE = 0
        $running = & docker compose ps --services --status running 2>$null
        if ($LASTEXITCODE -ne 0) {
            throw "Docker daemon atau docker compose tidak dapat dihubungi. Pastikan Docker Desktop berjalan."
        }
        $runningList = @($running | ForEach-Object { $_.Trim() } | Where-Object { $_ })
        if (($runningList -notcontains "db") -or ($runningList -notcontains "api")) {
            throw "Container 'db' dan 'api' harus sedang berjalan. Jalankan 'docker compose up -d' terlebih dahulu."
        }
    }

    if ($Mode -eq "Soft") {
        $softSql = @'
BEGIN;
TRUNCATE TABLE
    public.inundation_hotspot_reviews,
    public.audit_logs,
    public.user_sessions
RESTART IDENTITY CASCADE;

DELETE FROM public.inundation_hotspot_evidence he
USING public.flood_events fe
WHERE he.flood_event_id = fe.id
  AND fe.import_asset_id IS NULL;

DELETE FROM public.flood_event_areas fea
USING public.flood_events fe
WHERE fea.flood_event_id = fe.id
  AND fe.import_asset_id IS NULL;

DELETE FROM public.flood_events
WHERE import_asset_id IS NULL;
COMMIT;
'@
        Invoke-ComposeStep `
            -Title "Soft reset: clear reviews, manual test events, audit logs, and sessions (preserving imported D-10 BPBD events)" `
            -ComposeArgs @("exec", "-T", "db", "psql", "-U", $pgUser, "-d", $pgDb, "-v", "ON_ERROR_STOP=1") `
            -StdinText $softSql

        $recomputePy = @'
from sqlalchemy import or_, select, text

from app.core.config import get_settings
from app.core.database import create_db_engine, create_session_factory
from app.modules.events.service import _recompute_hotspot_evidence_state
from app.modules.hotspots.models import InundationHotspot

settings = get_settings()
engine = create_db_engine(settings.database_url)
SessionLocal = create_session_factory(engine)
try:
    with SessionLocal() as db:
        dirty = db.execute(
            select(InundationHotspot).where(
                or_(
                    InundationHotspot.review_status != "unreviewed",
                    InundationHotspot.reported_event_count > 0,
                    InundationHotspot.evidence_class == "confirmed",
                )
            )
        ).scalars().all()
        had_rejected = False
        for hs in dirty:
            if hs.review_status == "rejected":
                had_rejected = True
            hs.review_status = "unreviewed"
            _recompute_hotspot_evidence_state(db, hs)

        if had_rejected:
            db.execute(
                text(
                    """
                    UPDATE public.buildings b
                    SET in_active_hotspot = EXISTS (
                        SELECT 1
                        FROM public.inundation_hotspots h
                        WHERE h.region_id = b.region_id
                          AND h.is_current = true
                          AND h.within_region = true
                          AND h.review_status != 'rejected'
                          AND ST_Intersects(h.geom, ST_PointOnSurface(b.geom))
                    )
                    """
                )
            )
        db.commit()
        print(f"Recomputed {len(dirty)} hotspot(s); rebuilt_building_flags={had_rejected}")
finally:
    engine.dispose()
'@
        Invoke-ComposeStep `
            -Title "Soft reset: restore modified hotspot evidence classes and flags" `
            -ComposeArgs @("exec", "-T", "api", "python", "-") `
            -StdinText $recomputePy
    }
    else {
        $userTables = if ($SkipUsers) { "" } else { ",`n    public.user_roles,`n    public.users" }
        $fullSql = @"
BEGIN;
TRUNCATE TABLE
    public.exposure_features,
    public.exposure_results,
    public.inundation_hotspot_reviews,
    public.inundation_hotspot_evidence,
    public.inundation_hotspot_areas,
    public.inundation_hotspots,
    public.flood_event_areas,
    public.flood_events,
    public.rainfall_observations,
    public.population_grids,
    public.buildings,
    public.critical_facilities,
    public.rivers,
    public.hydrological_units,
    public.administrative_areas,
    public.data_quality_checks,
    public.map_layers,
    public.data_assets,
    public.analysis_run_inputs,
    public.analysis_runs,
    public.processing_logs,
    public.processing_jobs,
    public.datasets,
    public.audit_logs,
    public.user_sessions$userTables
RESTART IDENTITY CASCADE;
COMMIT;
"@
        Invoke-ComposeStep `
            -Title "Full reset: truncate volatile data tables (keeping roles/regions/methodologies)" `
            -ComposeArgs @("exec", "-T", "db", "psql", "-U", $pgUser, "-d", $pgDb, "-v", "ON_ERROR_STOP=1") `
            -StdinText $fullSql

        Invoke-ComposeStep `
            -Title "Ensure Alembic migrations are at head" `
            -ComposeArgs @("exec", "-T", "api", "alembic", "upgrade", "head")
    }

    if (-not $SkipUsers) {
        $demoUsers = @(
            @{ Label = "admin"; Args = @("bootstrap-admin", "--email", "admin@karawang.local", "--name", "Admin Karawang", "--password", $adminPw) },
            @{ Label = "analyst"; Args = @("create-user", "--email", "analyst@karawang.local", "--name", "Analis Karawang", "--role", "analyst", "--password", $analystPw, "--idempotent") },
            @{ Label = "viewer"; Args = @("create-user", "--email", "viewer@karawang.local", "--name", "Viewer Karawang", "--role", "viewer", "--password", $viewerPw, "--idempotent") }
        )
        foreach ($u in $demoUsers) {
            if ($DryRun) {
                Write-Host ""
                Write-Host "==> Ensure demo user: $($u.Label)" -ForegroundColor Cyan
                Write-Host "    [DRY-RUN] docker compose exec -T api python -m app.cli ... ($($u.Label)@karawang.local, password hidden)" -ForegroundColor Yellow
            }
            else {
                Invoke-ComposeStep `
                    -Title "Ensure demo user: $($u.Label)" `
                    -ComposeArgs (@("exec", "-T", "api", "python", "-m", "app.cli") + $u.Args)
            }
        }
    }

    if ($Mode -eq "Full") {
        foreach ($item in $FullManifests) {
            Invoke-ComposeStep `
                -Title "Import $($item.Name)" `
                -ComposeArgs (@("exec", "-T", "api", "python", "-m", "app.cli") + $item.Args)
        }

        $pemdaManifests = @(
            @{ Name = "D-01 Pemda Admin Boundaries"; RelPath = "data\inbox\d01_pemda_boundaries\manifest.json"; Args = @("import-vector", "--target", "admin", "--manifest", "/data/inbox/d01_pemda_boundaries/manifest.json", "--force") },
            @{ Name = "D-09/D-22 RBI & DPUPR Hydrology"; RelPath = "data\inbox\d09_pemda_hydrology\manifest.json"; Args = @("import-vector", "--target", "rivers", "--manifest", "/data/inbox/d09_pemda_hydrology/manifest.json", "--force") },
            @{ Name = "D-18 Hybrid Pemda + OSM Facilities"; RelPath = "data\inbox\d18_pemda_facilities\manifest.json"; Args = @("import-vector", "--target", "facilities", "--manifest", "/data/inbox/d18_pemda_facilities/manifest.json", "--force") },
            @{ Name = "D-14/D-15 RTRW 2025 Land Context"; RelPath = "data\inbox\d14_d15_rtrw_land_context\manifest.json"; Args = @("enrich-hotspots-land-context", "--manifest", "/data/inbox/d14_d15_rtrw_land_context/manifest.json", "--force") },
            @{ Name = "D-10 BPBD Flood Events"; RelPath = "data\inbox\d10_bpbd_flood_events\manifest.json"; Args = @("import-events", "--manifest", "/data/inbox/d10_bpbd_flood_events/manifest.json", "--force") }
        )
        foreach ($item in $pemdaManifests) {
            if (Test-Path (Join-Path $RepoRoot $item.RelPath)) {
                Invoke-ComposeStep `
                    -Title "Import $($item.Name)" `
                    -ComposeArgs (@("exec", "-T", "-e", "OGR_ORGANIZE_POLYGONS=SKIP", "api", "python", "-m", "app.cli") + $item.Args)
            }
        }

        Invoke-ComposeStep `
            -Title "Compute PostGIS exposure overlay (EPSG:32748)" `
            -ComposeArgs @("exec", "-T", "api", "python", "-m", "app.cli", "compute-exposure", "--region", "karawang")

        $optionalEvents = Join-Path $RepoRoot "data\inbox\pd13_flood_events\events.csv"
        if (Test-Path $optionalEvents) {
            Write-Host ""
            Write-Host "[INFO] Ditemukan file opsional data\inbox\pd13_flood_events\events.csv." -ForegroundColor Yellow
            Write-Host "       Impor manual bila diperlukan: docker compose exec api python -m app.cli import-events --csv /data/inbox/pd13_flood_events/events.csv"
        }
    }

    $Stopwatch.Stop()
    Write-Host ""
    Write-Host "DEMO DB RESET ($Mode) SELESAI dalam $([math]::Round($Stopwatch.Elapsed.TotalSeconds, 1))s." -ForegroundColor Green
    exit 0
}
catch {
    $Stopwatch.Stop()
    Write-Host ""
    Write-Host "DEMO DB RESET GAGAL: $_" -ForegroundColor Red
    exit 1
}
finally {
    Pop-Location
}
