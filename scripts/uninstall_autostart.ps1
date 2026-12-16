# LocalHub - remove autostart
$startup = [Environment]::GetFolderPath('Startup')
$target = Join-Path $startup 'LocalHub.vbs'
if (Test-Path $target) { Remove-Item $target -Force; Write-Host '[OK] Autostart removed: ' $target }
else { Write-Host '[INFO] No autostart entry found.' }
