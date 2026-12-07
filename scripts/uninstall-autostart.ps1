# Lepas Scheduled Task backend STucil dan hentikan proses backend-nya.
$ErrorActionPreference = "Continue"

$taskName = "STucil Backend"

Stop-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue

$listening = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if ($listening) {
    Stop-Process -Id $listening[0].OwningProcess -Force -ErrorAction SilentlyContinue
    Write-Host "Proses backend (PID $($listening[0].OwningProcess)) dihentikan."
}

Write-Host "Autostart backend STucil sudah dilepas."
