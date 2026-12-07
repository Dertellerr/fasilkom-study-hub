# Jalankan backend STucil (port 8000) untuk sesi ini.
# Dipakai oleh Scheduled Task "STucil Backend" (lihat install-autostart.ps1)
# dan aman dijalankan berkali-kali: bila port 8000 sudah dipakai, script
# langsung keluar tanpa membuka instance kedua.
$ErrorActionPreference = "Continue"

$repoRoot = Split-Path -Parent $PSScriptRoot
$python = Join-Path $repoRoot "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Error "Venv tidak ditemukan di $python. Jalankan dulu: backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt (atau buat venv-nya dengan uv venv backend/.venv)."
    exit 1
}

$logDir = Join-Path $repoRoot "backend\logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$logFile = Join-Path $logDir "backend-service.log"

Set-Location $repoRoot

# Loop supervisor: bila uvicorn mati/crash, nyalakan lagi setelah 3 detik.
# Bila port 8000 sedang dipakai proses lain (mis. uvicorn manual), tunggu
# sampai bebas dulu agar tidak berebut port.
# Loop luar menangkap interupsi console (Ctrl+C dari event sistem yang
# kadang menyapu proses background) lalu menyalakan backend lagi, alih-alih
# script ikut mati. Scheduled Task juga punya trigger berkala 5 menit
# sebagai jaring pengaman terakhir (lihat install-autostart.ps1).
while ($true) {
    try {
        while ($true) {
            $listening = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
            if ($listening) {
                Start-Sleep -Seconds 10
                continue
            }

            Add-Content -Path $logFile -Value "`n===== $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') backend dimulai ====="
            # Redirection lewat cmd.exe agar log bersih (redirection langsung
            # PowerShell 5.1 menulis UTF-16 dan mengubah stderr uvicorn
            # menjadi error record).
            $commandLine = "`"$python`" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 >> `"$logFile`" 2>&1"
            & cmd.exe /c $commandLine
            $exitCode = $LASTEXITCODE
            Add-Content -Path $logFile -Value "===== $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') backend berhenti (exit $exitCode), restart dalam 3 detik... ====="
            Start-Sleep -Seconds 3
        }
    }
    catch {
        Add-Content -Path $logFile -Value "===== $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') supervisor terinterupsi ($($_.Exception.GetType().Name)), menyalakan ulang dalam 3 detik... ====="
        Start-Sleep -Seconds 3
    }
}
