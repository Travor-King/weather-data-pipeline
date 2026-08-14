# Triggers one live weather extraction and appends the output to a log file.
# Meant to be run by Windows Task Scheduler on a schedule (see README for setup).
#
# Usage: powershell -File .\scripts\run_extraction.ps1

# Resolve the project root relative to this script's location,
# so this works no matter what folder Task Scheduler runs from.
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectDir = Split-Path -Parent $ScriptDir
$LogDir = Join-Path $ProjectDir "data\logs"
$LogFile = Join-Path $LogDir "extraction.log"

New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
Set-Location $ProjectDir

$timestamp = (Get-Date).ToUniversalTime().ToString("yyyy-MM-dd HH:mm:ss")
Add-Content -Path $LogFile -Value "===== Run started: $timestamp UTC ====="

docker compose run --rm app *>> $LogFile

$timestamp = (Get-Date).ToUniversalTime().ToString("yyyy-MM-dd HH:mm:ss")
Add-Content -Path $LogFile -Value "===== Run finished: $timestamp UTC ====="
Add-Content -Path $LogFile -Value ""
