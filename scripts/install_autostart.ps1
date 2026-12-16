# LocalHub - install autostart (no admin rights required)
# Copies a hidden VBS launcher into the current user's Startup folder.
$ErrorActionPreference = 'Stop'
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$AppDir = Split-Path -Parent $ScriptDir

# Locate pythonw.exe
$pyw = $null
$py = Get-Command python -ErrorAction SilentlyContinue
if ($py) {
    $candidate = Join-Path (Split-Path -Parent $py.Source) 'pythonw.exe'
    if (Test-Path $candidate) { $pyw = $candidate }
}
if (-not $pyw) {
    $w = (& where.exe pythonw 2>$null | Select-Object -First 1)
    if ($w -and (Test-Path $w)) { $pyw = $w }
}
if (-not $pyw) {
    try {
        $exe = (& py -3 -c "import sys;print(sys.executable)" 2>$null | Select-Object -First 1)
        if ($exe) {
            $candidate = Join-Path (Split-Path -Parent $exe) 'pythonw.exe'
            if (Test-Path $candidate) { $pyw = $candidate }
        }
    } catch { }
}
if (-not $pyw) { Write-Host '[ERROR] pythonw.exe not found. Install Python 3 first.' -ForegroundColor Red; exit 1 }

$startup = [Environment]::GetFolderPath('Startup')
$target = Join-Path $startup 'LocalHub.vbs'
$prebuilt = Join-Path $ScriptDir 'LocalHub.vbs'
try {
    if (Test-Path $prebuilt) {
        Copy-Item $prebuilt $target -Force
    } else {
        $template = Get-Content (Join-Path $ScriptDir 'start_hidden.vbs') -Raw
        $content = $template.Replace('__PYTHONW__', $pyw).Replace('__APPDIR__', $AppDir)
        # WSH needs ANSI/UTF-16; content here is ASCII-only.
        [System.IO.File]::WriteAllText($target, $content, [System.Text.Encoding]::ASCII)
    }
} catch {
    Write-Host '[ERROR] Cannot write to Startup folder:' -ForegroundColor Red
    Write-Host ('        ' + $_.Exception.Message)
    Write-Host '        Manual fix: Win+R -> shell:startup -> copy scripts\LocalHub.vbs there.'
    exit 3
}

Write-Host '[OK] Autostart installed: ' $target
Write-Host '     Python: ' $pyw
Write-Host '     App   : ' $AppDir

# Start now if not already listening on the configured port
$port = 8787
$listening = $false
try {
    $listening = [bool](Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)
} catch {
    $lines = & netstat -ano -p tcp 2>$null
    $listening = [bool]($lines | Select-String (":$port\s+.*LISTENING"))
}
if ($listening) {
    Write-Host "[INFO] Port $port already in use - LocalHub may already be running." -ForegroundColor Yellow
} else {
    & wscript.exe $target
    Start-Sleep -Seconds 2
    Write-Host "[OK] LocalHub launched: http://127.0.0.1:$port"
}
