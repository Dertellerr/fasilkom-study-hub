# Pasang backend (8000) dan frontend (3000) STucil sebagai Scheduled Task
# Windows:
# - otomatis nyala setiap kamu login Windows
# - restart otomatis bila crash (loop supervisor di start-*.ps1)
# - jalan sembunyi di background, tanpa terminal terbuka
#
# Jalankan sekali saja:
#   powershell -ExecutionPolicy Bypass -File scripts\install-autostart.ps1
$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot

$logonTrigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME

# Jaring pengaman: picu ulang tiap 1 menit. Bila supervisor sedang hidup,
# picu ini diabaikan (MultipleInstances IgnoreNew); bila supervisor mati
# karena sebab apa pun (Ctrl+C ganda, sleep, dll.), proses hidup lagi
# paling lambat pada picu berikutnya (plus waktu startup-nya).
$repeatTrigger = New-ScheduledTaskTrigger `
    -Once `
    -At (Get-Date).AddMinutes(1) `
    -RepetitionInterval (New-TimeSpan -Minutes 1) `
    -RepetitionDuration (New-TimeSpan -Days 365)

$triggers = @($logonTrigger, $repeatTrigger)

$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Seconds 0) `
    -RestartCount 999 `
    -RestartInterval (New-TimeSpan -Minutes 1) `
    -MultipleInstances IgnoreNew

$services = @(
    @{
        TaskName    = "STucil Backend"
        Script      = Join-Path $PSScriptRoot "start-backend.ps1"
        Description = "Backend STucil (FastAPI port 8000) untuk pengembangan lokal."
        Port        = 8000
        Log         = "backend\logs\backend-service.log"
    },
    @{
        TaskName    = "STucil Frontend"
        Script      = Join-Path $PSScriptRoot "start-frontend.ps1"
        Description = "Frontend STucil (Next.js dev port 3000) untuk pengembangan lokal."
        Port        = 3000
        Log         = "backend\logs\frontend-service.log"
    }
)

$hiddenLauncher = Join-Path $PSScriptRoot "run-hidden.vbs"

foreach ($service in $services) {
    # Launcher VBS menjalankan PowerShell supervisor tanpa console sama
    # sekali (tidak ada jendela terminal yang muncul/tertinggal kosong).
    $action = New-ScheduledTaskAction `
        -Execute "wscript.exe" `
        -Argument "//B //Nologo `"$hiddenLauncher`" `"$($service.Script)`"" `
        -WorkingDirectory $repoRoot

    # Task yang sudah jalan tidak bisa start kedua (MultipleInstances
    # IgnoreNew), jadi hentikan dulu agar proses lama (kode sebelum
    # git pull, mis. belum ada /api/sources) benar-benar diganti.
    # Tanpa ini, menjalankan ulang script ini setelah pull tidak
    # me-restart backend yang sedang berjalan.
    Stop-ScheduledTask -TaskName $service.TaskName -ErrorAction SilentlyContinue
    $deadline = (Get-Date).AddSeconds(20)
    while ((Get-Date) -lt $deadline -and (Get-NetTCPConnection -LocalPort $service.Port -State Listen -ErrorAction SilentlyContinue)) {
        Start-Sleep -Milliseconds 500
    }
    $listener = Get-NetTCPConnection -LocalPort $service.Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($listener) {
        Stop-Process -Id $listener.OwningProcess -Force -ErrorAction SilentlyContinue
        Start-Sleep -Seconds 1
    }

    Register-ScheduledTask `
        -TaskName $service.TaskName `
        -Action $action `
        -Trigger $triggers `
        -Settings $settings `
        -Description $service.Description `
        -Force | Out-Null

    Write-Host "Task '$($service.TaskName)' terpasang. Menjalankannya sekarang..."
    Start-ScheduledTask -TaskName $service.TaskName
}

Start-Sleep -Seconds 8
foreach ($service in $services) {
    $listening = Get-NetTCPConnection -LocalPort $service.Port -State Listen -ErrorAction SilentlyContinue
    if ($listening) {
        Write-Host "$($service.TaskName) aktif di port $($service.Port) (PID $($listening[0].OwningProcess)). Log: $($service.Log)"
    } else {
        Write-Warning "$($service.TaskName) belum terlihat di port $($service.Port). Cek log di $($service.Log) atau status task: Get-ScheduledTask -TaskName '$($service.TaskName)' | Get-ScheduledTaskInfo"
    }
}
Write-Host "Untuk melepas: powershell -ExecutionPolicy Bypass -File scripts\uninstall-autostart.ps1"
