# Lepas Scheduled Task backend+frontend STucil dan hentikan prosesnya.
$ErrorActionPreference = "Continue"

foreach ($taskName in @("STucil Backend", "STucil Frontend")) {
    Stop-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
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
