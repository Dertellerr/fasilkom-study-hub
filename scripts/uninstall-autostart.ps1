# Lepas Scheduled Task backend+frontend STucil dan hentikan prosesnya.
$ErrorActionPreference = "Continue"

foreach ($taskName in @("STucil Backend", "STucil Frontend")) {
    Stop-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
}

# Supervisor yang berjalan lewat launcher VBS bisa tertinggal sebagai
# proses PowerShell yatim setelah task distop; matikan juga mereka
# (jangan sampai loop-nya menyalakan backend lagi setelah ini).
Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" |
    Where-Object {
        $_.CommandLine -like "*start-backend.ps1*" -or
        $_.CommandLine -like "*start-frontend.ps1*"
    } |
    ForEach-Object {
        Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
        Write-Host "Supervisor (PID $($_.ProcessId)) dihentikan."
    }

foreach ($taskName in @("STucil Backend", "STucil Frontend")) {
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue
}

foreach ($port in @(8000, 3000)) {
    $listening = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    if ($listening) {
        Stop-Process -Id $listening[0].OwningProcess -Force -ErrorAction SilentlyContinue
        Write-Host "Proses di port $port (PID $($listening[0].OwningProcess)) dihentikan."
    }
}

Write-Host "Autostart backend+frontend STucil sudah dilepas."
