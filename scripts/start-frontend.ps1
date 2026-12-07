# Jalankan frontend STucil (Next.js dev server, port 3000) untuk sesi ini.
# Dipakai oleh Scheduled Task "STucil Frontend" (lihat install-autostart.ps1).
# Loop supervisor: bila dev server mati, nyalakan lagi setelah 3 detik.
# Bila port 3000 sudah dipakai proses lain, tunggu sampai bebas dulu.
$ErrorActionPreference = "Continue"

$repoRoot = Split-Path -Parent $PSScriptRoot

# Node dikelola fnm di mesin ini; npm.cmd dicari dari instalasi fnm tanpa
# bergantung pada PATH shell interaktif (Scheduled Task tidak memuat profil).
$fnmDir = if ($env:FNM_DIR) { $env:FNM_DIR } else { Join-Path $env:APPDATA "fnm" }
$npmCmd = Get-ChildItem (Join-Path $fnmDir "node-versions\*\installation\npm.cmd") -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 1 -ExpandProperty FullName
if (-not $npmCmd) {
    $npmCmd = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
}
if (-not $npmCmd) {
    Write-Error "npm.cmd tidak ditemukan (dicek di $fnmDir\\node-versions\\*\\installation dan PATH). Pasang Node dulu, mis. dengan fnm."
    exit 1
}
$nodeDir = Split-Path -Parent $npmCmd
$env:Path = "$nodeDir;$env:Path"

$logDir = Join-Path $repoRoot "backend\logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$logFile = Join-Path $logDir "frontend-service.log"

Set-Location $repoRoot

while ($true) {
    try {
        while ($true) {
            $listening = Get-NetTCPConnection -LocalPort 3000 -State Listen -ErrorAction SilentlyContinue
            if ($listening) {
                Start-Sleep -Seconds 10
                continue
            }

            Add-Content -Path $logFile -Value "`n===== $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') frontend dimulai (npm: $npmCmd) ====="
            $commandLine = "`"$npmCmd`" run dev >> `"$logFile`" 2>&1"
            & cmd.exe /c $commandLine
            $exitCode = $LASTEXITCODE
            Add-Content -Path $logFile -Value "===== $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') frontend berhenti (exit $exitCode), restart dalam 3 detik... ====="
            Start-Sleep -Seconds 3
        }
    }
    catch {
        Add-Content -Path $logFile -Value "===== $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') supervisor frontend terinterupsi ($($_.Exception.GetType().Name)), menyalakan ulang dalam 3 detik... ====="
        Start-Sleep -Seconds 3
    }
}
