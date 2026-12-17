<#
.SYNOPSIS
    Local quality gate for Flood Intelligence Platform (ADR-035).

.DESCRIPTION
    Runs Docker Compose validation, Python lint/format/typecheck/tests (api + tiler),
    and Next.js format/lint/typecheck/tests/build.

.PARAMETER WithIntegration
    Also run live PostgreSQL/PostGIS and Alembic upgrade/downgrade/upgrade tests
    against the local test database (requires the `db` container to be healthy).

.PARAMETER SkipBuild
    Skip `pnpm build` for faster inner-loop checks.

.PARAMETER WithE2E
    Also run Playwright smoke tests against a live local server
    (requires Docker stack + Next.js listening on http://127.0.0.1:3000 or PLAYWRIGHT_BASE_URL).
#>
[CmdletBinding()]
param(
    [switch]$WithIntegration,
    [switch]$SkipBuild,
    [switch]$WithE2E
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$env:UV_LINK_MODE = "copy"
$Stopwatch = [System.Diagnostics.Stopwatch]::StartNew()

function Invoke-Step {
    param(
        [Parameter(Mandatory = $true)][string]$Title,
        [Parameter(Mandatory = $true)][string]$WorkingDirectory,
        [Parameter(Mandatory = $true)][scriptblock]$Command
    )

    Write-Host ""
    Write-Host "==> $Title" -ForegroundColor Cyan
    Push-Location $WorkingDirectory
    try {
        $global:LASTEXITCODE = 0
        & $Command
        if ($LASTEXITCODE -ne 0) {
            throw "Step failed (exit code $LASTEXITCODE): $Title"
        }
        Write-Host "[PASS] $Title" -ForegroundColor Green
    }
    finally {
        Pop-Location
    }
}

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

try {
    # 1. Docker Compose configuration validation
    Invoke-Step -Title "Docker Compose config validation" -WorkingDirectory $RepoRoot -Command {
        $envFile = Join-Path $RepoRoot ".env"
        if (Test-Path $envFile) {
            docker compose config --quiet
        }
        else {
            docker compose --env-file (Join-Path $RepoRoot ".env.example") config --quiet
        }
    }

    # 2. Backend API checks
    $ApiDir = Join-Path $RepoRoot "services\api"
    Invoke-Step -Title "API: ruff format check" -WorkingDirectory $ApiDir -Command {
        uv run ruff format --check .
    }
    Invoke-Step -Title "API: ruff lint" -WorkingDirectory $ApiDir -Command {
        uv run ruff check .
    }
    Invoke-Step -Title "API: mypy strict" -WorkingDirectory $ApiDir -Command {
        uv run mypy app tests
    }
    Invoke-Step -Title "API: pytest (unit & API)" -WorkingDirectory $ApiDir -Command {
        uv run pytest -m "not integration"
    }

    if ($WithIntegration) {
        $dotEnv = Read-DotEnv -Path (Join-Path $RepoRoot ".env")
        $dbPort = if ($dotEnv.ContainsKey("DB_PORT")) { $dotEnv["DB_PORT"] } else { "5433" }
        $pgDb = if ($dotEnv.ContainsKey("POSTGRES_DB")) { $dotEnv["POSTGRES_DB"] } else { "fip" }
        $appPw = if ($dotEnv.ContainsKey("FIP_APP_PASSWORD")) { $dotEnv["FIP_APP_PASSWORD"] } else { "local_dev_app_password" }
        $migPw = if ($dotEnv.ContainsKey("FIP_MIGRATOR_PASSWORD")) { $dotEnv["FIP_MIGRATOR_PASSWORD"] } else { "local_dev_migrator_password" }

        $env:TEST_DATABASE_URL = "postgresql+psycopg://fip_app:${appPw}@127.0.0.1:${dbPort}/${pgDb}_test"
        $env:TEST_DATABASE_MIGRATOR_URL = "postgresql+psycopg://fip_migrator:${migPw}@127.0.0.1:${dbPort}/${pgDb}_test"

        Invoke-Step -Title "API: pytest (PostGIS & Alembic integration)" -WorkingDirectory $ApiDir -Command {
            uv run pytest -m integration
        }
    }

    # 3. Custom TiTiler checks
    $TilerDir = Join-Path $RepoRoot "services\tiler"
    Invoke-Step -Title "Tiler: ruff format check" -WorkingDirectory $TilerDir -Command {
        uv run ruff format --check .
    }
    Invoke-Step -Title "Tiler: ruff lint" -WorkingDirectory $TilerDir -Command {
        uv run ruff check .
    }
    Invoke-Step -Title "Tiler: mypy strict" -WorkingDirectory $TilerDir -Command {
        uv run mypy tiler tests
    }
    Invoke-Step -Title "Tiler: pytest" -WorkingDirectory $TilerDir -Command {
        uv run pytest
    }

    # 4. Frontend Next.js checks
    $WebDir = Join-Path $RepoRoot "apps\web"
    Invoke-Step -Title "Web: prettier format check" -WorkingDirectory $WebDir -Command {
        pnpm format:check
    }
    Invoke-Step -Title "Web: eslint" -WorkingDirectory $WebDir -Command {
        pnpm lint
    }
    Invoke-Step -Title "Web: tsc --noEmit" -WorkingDirectory $WebDir -Command {
        pnpm typecheck
    }
    Invoke-Step -Title "Web: vitest" -WorkingDirectory $WebDir -Command {
        pnpm test
    }
    if (-not $SkipBuild) {
        Invoke-Step -Title "Web: next build" -WorkingDirectory $WebDir -Command {
            pnpm build
        }
    }
    if ($WithE2E) {
        Invoke-Step -Title "Web: Playwright E2E smoke test" -WorkingDirectory $WebDir -Command {
            pnpm test:e2e
        }
    }

    $Stopwatch.Stop()
    Write-Host ""
    Write-Host "ALL QUALITY GATE CHECKS PASSED in $([math]::Round($Stopwatch.Elapsed.TotalSeconds, 1))s." -ForegroundColor Green
    exit 0
}
catch {
    $Stopwatch.Stop()
    Write-Host ""
    Write-Host "QUALITY GATE FAILED: $_" -ForegroundColor Red
    exit 1
}
