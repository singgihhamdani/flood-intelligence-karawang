<#
.SYNOPSIS
    Pack shared geoprocessing/gee code, Karawang config, and PD-01 GeoJSONs into a POSIX-compliant
    ZIP (forward-slash paths for Linux/Google Colab compatibility).

.DESCRIPTION
    Creates data/inbox/fip_colab_bundle.zip containing:
      - app/__init__.py
      - app/geoprocessing/__init__.py
      - app/geoprocessing/gee/*.py
      - config/regions/karawang.json
      - inputs/pd01_hdx_boundaries/karawang_admin_aoi.geojson (if present)
      - inputs/pd01_hdx_boundaries/karawang_districts.geojson (if present)
      - inputs/pd01_hdx_boundaries/manifest.json (if present)
      - git_commit.txt
#>
[CmdletBinding()]
param(
    [string]$OutputZip = "data\inbox\fip_colab_bundle.zip"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$TargetZip = if ([System.IO.Path]::IsPathRooted($OutputZip)) { $OutputZip } else { Join-Path $RepoRoot $OutputZip }

$StageDir = Join-Path ([System.IO.Path]::GetTempPath()) ("fip_colab_bundle_" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force -Path $StageDir | Out-Null

try {
    # 1. Shared Python module: app/geoprocessing/gee
    $GeeDest = Join-Path $StageDir "app\geoprocessing\gee"
    New-Item -ItemType Directory -Force -Path $GeeDest | Out-Null
    Copy-Item (Join-Path $RepoRoot "services\api\app\__init__.py") (Join-Path $StageDir "app\__init__.py")
    Copy-Item (Join-Path $RepoRoot "services\api\app\geoprocessing\__init__.py") (Join-Path $StageDir "app\geoprocessing\__init__.py")
    Copy-Item (Join-Path $RepoRoot "services\api\app\geoprocessing\gee\*.py") $GeeDest

    # 2. Region configuration
    $ConfigDest = Join-Path $StageDir "config\regions"
    New-Item -ItemType Directory -Force -Path $ConfigDest | Out-Null
    Copy-Item (Join-Path $RepoRoot "config\regions\karawang.json") $ConfigDest

    # 3. PD-01 Karawang AOI & districts GeoJSONs (needed by N0, N1, N3)
    $Pd01Src = Join-Path $RepoRoot "data\inbox\pd01_hdx_boundaries"
    $Pd01Dest = Join-Path $StageDir "inputs\pd01_hdx_boundaries"
    if (Test-Path $Pd01Src) {
        New-Item -ItemType Directory -Force -Path $Pd01Dest | Out-Null
        foreach ($name in @("karawang_admin_aoi.geojson", "karawang_districts.geojson", "manifest.json")) {
            $file = Join-Path $Pd01Src $name
            if (Test-Path $file) {
                Copy-Item $file $Pd01Dest
            }
        }
    }
    else {
        Write-Warning "PD-01 folder not found at $Pd01Src. Run scripts/data/fetch_hdx_boundaries.py first."
    }

    # 3b. Official BPBD D-10 validation events CSV (needed by N5 v1-validated quantitative check)
    $BpbdSrc = Join-Path $RepoRoot "data\inbox\d10_bpbd_flood_events\karawang_bpbd_flood_events.csv"
    if (Test-Path $BpbdSrc) {
        $BpbdDest = Join-Path $StageDir "inputs\d10_bpbd_flood_events"
        New-Item -ItemType Directory -Force -Path $BpbdDest | Out-Null
        Copy-Item $BpbdSrc $BpbdDest
    }

    # 3c. Official D-01 309 village boundaries GPKG (needed by N5 village-polygon BPBD evaluation)
    $VillSrc = Join-Path $RepoRoot "data\inbox\d01_pemda_boundaries\karawang_admin_ajudikasi.gpkg"
    if (Test-Path $VillSrc) {
        $VillDest = Join-Path $StageDir "inputs\d01_pemda_boundaries"
        New-Item -ItemType Directory -Force -Path $VillDest | Out-Null
        Copy-Item $VillSrc $VillDest
    }

    # 4. Record current local git commit for manifest traceability (ADR-033)
    Push-Location $RepoRoot
    try {
        $commit = (git rev-parse --short HEAD 2>$null)
        if (-not $commit) { $commit = "uncommitted" }
        [System.IO.File]::WriteAllText((Join-Path $StageDir "git_commit.txt"), $commit.Trim() + "`n", [System.Text.UTF8Encoding]::new($false))
    }
    finally {
        Pop-Location
    }

    $TargetParent = Split-Path -Parent $TargetZip
    if ($TargetParent) {
        New-Item -ItemType Directory -Force -Path $TargetParent | Out-Null
    }
    if (Test-Path $TargetZip) {
        Remove-Item $TargetZip -Force
    }

    # Build ZIP with POSIX forward-slash entry names (PowerShell 5.1 Compress-Archive writes '\' which breaks Linux/Colab)
    $PyScript = @'
import sys, zipfile
from pathlib import Path

stage = Path(sys.argv[1])
target = Path(sys.argv[2])
with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
    for file_path in sorted(stage.rglob("*")):
        if file_path.is_file():
            arcname = file_path.relative_to(stage).as_posix()
            zf.write(file_path, arcname=arcname)
'@
    $PyScript | python - $StageDir $TargetZip
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to create POSIX ZIP archive via Python zipfile."
    }

    $sizeKB = [math]::Round((Get-Item $TargetZip).Length / 1KB, 1)
    Write-Host "[OK] Created POSIX Colab bundle: $TargetZip ($sizeKB KB)" -ForegroundColor Green
}
finally {
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $StageDir
}
