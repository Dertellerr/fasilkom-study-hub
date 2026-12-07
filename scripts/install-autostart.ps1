# Pasang backend STucil sebagai Scheduled Task Windows:
# - otomatis nyala setiap kamu login Windows
# - restart otomatis bila crash (maks. 999x, jeda 1 menit)
# - jalan sembunyi di background, tanpa terminal terbuka
#
# Jalankan sekali saja:
#   powershell -ExecutionPolicy Bypass -File scripts\install-autostart.ps1
$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$startScript = Join-Path $PSScriptRoot "start-backend.ps1"
$taskName = "STucil Backend"

$action = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$startScript`"" `
    -WorkingDirectory $repoRoot

$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME

$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Seconds 0) `
    -RestartCount 999 `
    -RestartInterval (New-TimeSpan -Minutes 1) `
    -MultipleInstances IgnoreNew

Register-ScheduledTask `
    -TaskName $taskName `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Description "Backend STucil (FastAPI port 8000) untuk pengembangan lokal." `
    -Force | Out-Null

Write-Host "Task '$taskName' terpasang. Menjalankannya sekarang..."
Start-ScheduledTask -TaskName $taskName

Start-Sleep -Seconds 4
$listening = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if ($listening) {
    Write-Host "Backend aktif di 127.0.0.1:8000 (PID $($listening[0].OwningProcess))."
    Write-Host "Log: backend\logs\backend-service.log"
} else {
    Write-Warning "Backend belum terlihat di port 8000. Cek log di backend\logs\backend-service.log atau status task: Get-ScheduledTask -TaskName '$taskName' | Get-ScheduledTaskInfo"
}
Write-Host "Untuk melepas: powershell -ExecutionPolicy Bypass -File scripts\uninstall-autostart.ps1"
