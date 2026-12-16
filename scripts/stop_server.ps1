# LocalHub - stop the running backend (only kills the process listening on the port)
$port = 8787
$lines = & netstat -ano -p tcp 2>$null
$found = @($lines | Select-String (":$port\s+.*LISTENING"))
if ($found.Count -eq 0) { Write-Host "[INFO] No service listening on port $port."; exit 0 }
$pids = @($found | ForEach-Object { ($_.ToString().Trim() -split '\s+')[-1] } | Sort-Object -Unique)
foreach ($p in $pids) {
    try {
        $proc = Get-Process -Id $p -ErrorAction Stop
        Write-Host ("[OK] Stopping PID {0} ({1})" -f $p, $proc.ProcessName)
        Stop-Process -Id $p -Force
    } catch { Write-Host ("[WARN] Cannot stop PID {0}: {1}" -f $p, $_.Exception.Message) }
}
