<#
.SYNOPSIS
    Install an optional local Git pre-commit hook that runs scripts/check.ps1 -SkipBuild.
#>
[CmdletBinding()]
param()

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$HookPath = Join-Path $RepoRoot ".git\hooks\pre-commit"

$HookContent = @'
#!/usr/bin/env sh
set -eu
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "./scripts/check.ps1" -SkipBuild
'@

$Normalized = $HookContent -replace "`r`n", "`n"
[System.IO.File]::WriteAllText($HookPath, $Normalized, [System.Text.UTF8Encoding]::new($false))
Write-Host "Installed local pre-commit hook at $HookPath" -ForegroundColor Green
