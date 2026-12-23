<#
.SYNOPSIS
    Installs this fork's servicestudio-mcp-oml skill into the Claude Code skills
    directory, keeping a backup of the skill that was there so you can switch back.

.DESCRIPTION
    The fork and the official skill use the same folder name, so only one of them can
    be installed at a time. This script moves the installed official skill to
    %USERPROFILE%\.claude\skill-backups\servicestudio-mcp-oml\<timestamp> (outside the
    skills directory, so Claude Code doesn't load it) before installing the fork.
    -Restore removes the fork and puts the latest backup back.

    The fork also installs its companion skills (tidy-action-flow, refactor-action-flow and
    rename-actions) next to it. The official skill has no such folders, so they are simply
    replaced on install and removed on -Restore.

    The MCP server is not part of the skill: both use the one built into Service Studio,
    so the port and the MCP registration stay as they are.

.PARAMETER Source
    Path to a local checkout of the fork to copy from, instead of cloning it.

.PARAMETER Branch
    Branch of the fork to clone when -Source is not given. Default: main.

.PARAMETER Restore
    Remove the fork and restore the most recent backup.

.PARAMETER Status
    Show which skill is installed and list the backups. Changes nothing.

.PARAMETER SkillsDir
    Claude Code skills directory. Default: %USERPROFILE%\.claude\skills.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\install-fork.ps1 -Source .

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\install-fork.ps1 -Restore
#>
[CmdletBinding()]
param(
    [string]$Source,
    [string]$Branch = "main",
    [switch]$Restore,
    [switch]$Status,
    [string]$SkillsDir = (Join-Path $env:USERPROFILE ".claude\skills")
)

$ErrorActionPreference = "Stop"

$RepoUrl = "https://github.com/keisuke-ota-adc/outsystems11-mcp.git"
$SkillName = "servicestudio-mcp-oml"
$CompanionSkills = @("tidy-action-flow", "refactor-action-flow", "rename-actions")
$MarkerName = ".fork-version"
$Target = Join-Path $SkillsDir $SkillName
$BackupRoot = Join-Path (Split-Path $SkillsDir -Parent) "skill-backups\$SkillName"

function Get-InstalledKind {
    if (-not (Test-Path $Target)) { return "none" }
    if (Test-Path (Join-Path $Target $MarkerName)) { return "fork" }
    return "other"
}

function Get-Backups {
    if (-not (Test-Path $BackupRoot)) { return @() }
    return @(Get-ChildItem -Directory $BackupRoot | Sort-Object Name)
}

function Show-Status {
    switch (Get-InstalledKind) {
        "none"  { Write-Host "Installed: nothing at $Target" }
        "fork"  { Write-Host "Installed: the fork"; Get-Content (Join-Path $Target $MarkerName) | ForEach-Object { Write-Host "  $_" } }
        "other" { Write-Host "Installed: a non-fork copy (the official skill, most likely) at $Target" }
    }
    $backups = Get-Backups
    if ($backups.Count -eq 0) { Write-Host "Backups: none" }
    else { Write-Host "Backups ($BackupRoot):"; $backups | ForEach-Object { Write-Host "  $($_.Name)" } }
}

if ($Status) { Show-Status; return }

function Remove-Companions {
    foreach ($c in $CompanionSkills) {
        $p = Join-Path $SkillsDir $c
        if (Test-Path $p) { Remove-Item -Recurse -Force $p; Write-Host "Removed the companion skill $c." }
    }
}

if ($Restore) {
    $kind = Get-InstalledKind
    if ($kind -ne "other") { Remove-Companions }
    if ($kind -eq "other") {
        Write-Host "The installed skill is not the fork. Nothing to restore."
        return
    }
    $backups = Get-Backups
    if ($backups.Count -eq 0) {
        if ($kind -eq "fork") { Remove-Item -Recurse -Force $Target; Write-Host "Removed the fork from $Target." }
        Write-Host "No backup found. To install the official skill, run the official installer: scripts\install.ps1 in https://github.com/OutSystems/outsystems11-mcp"
        return
    }
    if ($kind -eq "fork") { Remove-Item -Recurse -Force $Target }
    $latest = $backups[-1]
    Move-Item $latest.FullName $Target
    Write-Host "Restored the backup $($latest.Name) to $Target."
    Write-Host "Start a new Claude Code session for the skill to load."
    return
}

$TmpDir = $null
try {
    if ($Source) {
        $RepoDir = (Resolve-Path $Source).Path
    } else {
        if (-not (Get-Command git -ErrorAction SilentlyContinue)) { throw "git is required but not found on PATH." }
        $TmpDir = Join-Path ([System.IO.Path]::GetTempPath()) ([System.Guid]::NewGuid())
        New-Item -ItemType Directory -Path $TmpDir | Out-Null
        Write-Host "Cloning $RepoUrl ($Branch)..."
        git clone --depth 1 --branch $Branch $RepoUrl (Join-Path $TmpDir "repo")
        if ($LASTEXITCODE -ne 0) { throw "git clone failed." }
        $RepoDir = Join-Path $TmpDir "repo"
    }

    $SourceSkillPath = Join-Path $RepoDir $SkillName
    if (-not (Test-Path $SourceSkillPath)) { throw "'$SkillName' not found under $RepoDir" }

    New-Item -ItemType Directory -Path $SkillsDir -Force | Out-Null
    switch (Get-InstalledKind) {
        "other" {
            $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
            New-Item -ItemType Directory -Path $BackupRoot -Force | Out-Null
            $backup = Join-Path $BackupRoot $stamp
            Move-Item $Target $backup
            Write-Host "Backed up the installed skill to $backup"
        }
        "fork" { Remove-Item -Recurse -Force $Target }
    }
    Copy-Item -Recurse -Force $SourceSkillPath $Target
    foreach ($c in $CompanionSkills) {
        $from = Join-Path $RepoDir $c
        if (-not (Test-Path $from)) { continue }
        $to = Join-Path $SkillsDir $c
        if (Test-Path $to) { Remove-Item -Recurse -Force $to }
        Copy-Item -Recurse -Force $from $to
        Write-Host "Installed the companion skill $c to $to."
    }

    $commit = (git -C $RepoDir rev-parse --short HEAD 2>$null)
    $branchName = (git -C $RepoDir rev-parse --abbrev-ref HEAD 2>$null)
    @(
        "repository: $RepoUrl",
        "branch: $branchName",
        "commit: $commit",
        "installed: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
    ) | Set-Content -Encoding UTF8 (Join-Path $Target $MarkerName)

    Write-Host "Installed the fork's '$SkillName' to $Target (commit $commit)."
    Write-Host "Start a new Claude Code session for the skill to load. To switch back: scripts\install-fork.ps1 -Restore"
}
finally {
    if ($TmpDir -and (Test-Path $TmpDir)) { Remove-Item -Recurse -Force $TmpDir }
}
