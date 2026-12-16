# LocalHub - optional IIS reverse-proxy setup (RUN AS ADMINISTRATOR)
# IIS cannot host Python directly; it forwards requests to the LocalHub backend via ARR.
param([int]$Port = 8088)
$ErrorActionPreference = 'Stop'
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$AppDir = Split-Path -Parent $ScriptDir
$SiteDir = Join-Path $AppDir 'iis-site'
$AppCmd = Join-Path $env:windir 'System32\inetsrv\appcmd.exe'

function Write-Step($m) { Write-Host "`n=== $m ===" -ForegroundColor Cyan }

# --- 0. Admin check ---
$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Host '[ERROR] Please right-click and "Run as administrator".' -ForegroundColor Red
    Write-Host '        Enabling Windows features requires elevated privileges.'
    exit 1
}

# --- 1. Enable IIS if needed ---
Write-Step 'Checking IIS'
$svc = Get-Service W3SVC -ErrorAction SilentlyContinue
if (-not $svc) {
    Write-Host 'IIS not installed. Enabling Windows features (may take a few minutes)...'
    $features = @(
        'IIS-WebServerRole','IIS-WebServer','IIS-CommonHttpFeatures','IIS-StaticContent',
        'IIS-DefaultDocument','IIS-DirectoryBrowsing','IIS-HttpErrors','IIS-HttpRedirect',
        'IIS-ApplicationDevelopment','IIS-NetFxExtensibility45','IIS-ISAPIExtensions','IIS-ISAPIFilter',
        'IIS-HealthAndDiagnostics','IIS-HttpLogging','IIS-Security','IIS-RequestFiltering',
        'IIS-Performance','IIS-HttpCompressionStatic','IIS-WebServerManagementTools',
        'IIS-ManagementConsole','IIS-ManagementScriptingTools','IIS-HttpProxy'
    )
    foreach ($f in $features) {
        try { Enable-WindowsOptionalFeature -Online -FeatureName $f -All -NoRestart -ErrorAction Stop | Out-Null }
        catch { Write-Host ("  [skip] {0}: {1}" -f $f, $_.Exception.Message) -ForegroundColor Yellow }
    }
    $svc = Get-Service W3SVC -ErrorAction SilentlyContinue
}
if (-not $svc) { Write-Host '[ERROR] IIS still not available. Enable it via "Turn Windows features on or off".' -ForegroundColor Red; exit 1 }
Set-Service W3SVC -StartupType Automatic
if ($svc.Status -ne 'Running') { Start-Service W3SVC }
Write-Host '[OK] IIS is running and set to start automatically with Windows.'

# --- 2. Check ARR and URL Rewrite (third-party IIS modules) ---
Write-Step 'Checking ARR / URL Rewrite modules'
$rewrite = Test-Path (Join-Path $env:windir 'System32\inetsrv\rewrite.dll')
$arr = $false
foreach ($p in @("$env:ProgramFiles\IIS\Application Request Routing", "${env:ProgramFiles(x86)}\IIS\Application Request Routing")) {
    if (Test-Path $p) { $arr = $true }
}
if (-not $rewrite -or -not $arr) {
    Write-Host '[BLOCKED] IIS reverse proxy needs two free Microsoft add-ons:' -ForegroundColor Yellow
    if (-not $rewrite) { Write-Host '  URL Rewrite 2.1 : https://www.iis.net/downloads/microsoft/url-rewrite' }
    if (-not $arr)     { Write-Host '  ARR 3.0         : https://www.iis.net/downloads/microsoft/application-request-routing' }
    Write-Host 'Install both (as administrator), then run this script again.'
    Write-Host 'NOTE: IIS alone CANNOT run this Python app - the modules are required.'
    exit 2
}
Write-Host '[OK] ARR and URL Rewrite detected.'

# --- 3. Enable ARR proxy ---
Write-Step 'Enabling ARR proxy'
& $AppCmd set config -section:system.webServer/proxy '/enabled:"True"' /commit:apphost | Out-Null
Write-Host '[OK] ARR proxy enabled.'

# --- 4. Create IIS site ---
Write-Step "Creating IIS site on port $Port"
New-Item -ItemType Directory -Path $SiteDir -Force | Out-Null
Copy-Item (Join-Path $ScriptDir 'web.config') (Join-Path $SiteDir 'web.config') -Force
$existing = & $AppCmd list site /name:LocalHub 2>$null
if ($existing) {
    & $AppCmd delete site LocalHub | Out-Null
}
& $AppCmd add apppool /name:LocalHubProxy /managedRuntimeVersion:'' | Out-Null
& $AppCmd add site /name:LocalHub /physicalPath:$SiteDir /bindings:"http/*:${Port}:" | Out-Null
& $AppCmd set app 'LocalHub/' /applicationPool:LocalHubProxy | Out-Null
Write-Host ("[OK] Site created. Open http://localhost:{0}/" -f $Port)

# --- 5. Reminder about backend autostart ---
Write-Step 'Final step'
Write-Host 'IIS is only a front door. The Python backend must also auto-start:'
Write-Host ('  powershell -ExecutionPolicy Bypass -File "{0}"' -f (Join-Path $ScriptDir 'install_autostart.ps1'))
Write-Host 'Both W3SVC (IIS) and the LocalHub VBS launcher start automatically at logon.'
