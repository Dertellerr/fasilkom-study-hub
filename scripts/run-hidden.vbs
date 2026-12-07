' Jalankan script PowerShell target tanpa window console sama sekali.
' Dipakai sebagai action Scheduled Task STucil (backend/frontend) agar
' tidak muncul jendela terminal kosong/berkedip di latar belakang.
' Argumen 1: path lengkap file .ps1 target.
Dim shell, scriptPath, command
scriptPath = WScript.Arguments(0)
Set shell = CreateObject("WScript.Shell")
command = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File """ & scriptPath & """"
' Window style 0 = tersembunyi; True = tunggu sampai script selesai
' (instance task tetap tercatat Running selama supervisor hidup).
shell.Run command, 0, True
