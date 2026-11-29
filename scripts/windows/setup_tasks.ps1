# Richtet zwei Aufgaben in der Windows-Aufgabenplanung ein (einmalig ausführen):
#   Rechtsklick auf die Datei -> "Mit PowerShell ausführen"   (oder: powershell -ExecutionPolicy Bypass -File setup_tasks.ps1)
# Entfernen:  Unregister-ScheduledTask -TaskName KryptoWaechter,KryptoBerater -Confirm:$false
param([int]$GuardianEveryHours = 2)

$dir = $PSScriptRoot
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -RunOnlyIfNetworkAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10)

# Wächter: bei jeder Anmeldung + danach alle N Stunden, solange der PC an ist.
$logon = New-ScheduledTaskTrigger -AtLogOn
$logon.Repetition = (New-ScheduledTaskTrigger -Once -At (Get-Date) `
    -RepetitionInterval (New-TimeSpan -Hours $GuardianEveryHours)).Repetition
Register-ScheduledTask -TaskName "KryptoWaechter" -Force -Settings $settings -Trigger $logon `
    -Action (New-ScheduledTaskAction -Execute "$dir\run_guardian.bat") | Out-Null

# Berater: einmal pro Anmeldung (öffnet den Bericht im Editor).
Register-ScheduledTask -TaskName "KryptoBerater" -Force -Settings $settings `
    -Trigger (New-ScheduledTaskTrigger -AtLogOn) `
    -Action (New-ScheduledTaskAction -Execute "$dir\run_advice.bat") | Out-Null

Write-Host "Fertig. Aufgaben 'KryptoWaechter' (alle $GuardianEveryHours h) und 'KryptoBerater' (bei Anmeldung) sind eingerichtet."
Write-Host "Logs: data\guardian.log und data\advice.log"
