# Nyalakan backend (8000) dan frontend (3000) di jendela terminal terpisah,
# hanya untuk yang belum jalan. Backend yang sudah jalan lewat Scheduled
# Task tidak dibuka lagi.
$ErrorActionPreference = "Continue"

$repoRoot = Split-Path -Parent $PSScriptRoot

$backend = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if (-not $backend) {
    Write-Host "Menyalakan backend di jendela baru..."
    Start-Process powershell.exe -WorkingDirectory $repoRoot -ArgumentList `
        "-NoProfile -ExecutionPolicy Bypass -Command `"backend\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --port 8000`""
} else {
    Write-Host "Backend sudah jalan di port 8000."
}

$frontend = Get-NetTCPConnection -LocalPort 3000 -State Listen -ErrorAction SilentlyContinue
if (-not $frontend) {
    Write-Host "Menyalakan frontend (npm run dev) di jendela baru..."
    Start-Process powershell.exe -WorkingDirectory $repoRoot -ArgumentList `
        "-NoProfile -ExecutionPolicy Bypass -Command `"npm run dev`""
} else {
    Write-Host "Frontend sudah jalan di port 3000."
}

Write-Host "Selesai. Buka http://localhost:3000"
