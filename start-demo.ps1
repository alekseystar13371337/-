param([int]$Port = 3000)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$runtime = Join-Path $root '.run'
New-Item -ItemType Directory -Path $runtime -Force | Out-Null
$backendPort = 8010
foreach ($checkPort in @($Port, $backendPort)) {
    if (Get-NetTCPConnection -State Listen -LocalPort $checkPort -ErrorAction SilentlyContinue) {
        throw "Port $checkPort is already in use."
    }
}

$pythonExe = Join-Path $root '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $pythonExe)) {
    python -m venv (Join-Path $root '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Could not create Python environment.' }
}
& $pythonExe -m pip install --disable-pip-version-check -q -r (Join-Path $root 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Python dependency installation failed.' }

if (-not (Test-Path -LiteralPath (Join-Path $frontend 'node_modules/next'))) {
    Push-Location $frontend
    try {
        npm.cmd ci --no-audit --no-fund
        if ($LASTEXITCODE -ne 0) { throw 'Next.js dependency installation failed.' }
    } finally { Pop-Location }
}

$envFile = Join-Path $runtime 'demo.env'
if (-not (Test-Path -LiteralPath $envFile)) {
    $dataKey = & $pythonExe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    $sessionKey = & $pythonExe -c "import secrets; print(secrets.token_urlsafe(64))"
    $lines = @("SPORTADMIN_DEMO=1", "DJANGO_DEBUG=0", "DJANGO_SECRET_KEY=$sessionKey", "SPORTADMIN_DATA_KEYS=$dataKey")
    [IO.File]::WriteAllLines($envFile, $lines)
}
$env:SPORTADMIN_DEMO = '1'
$env:SPORTADMIN_ENV_FILE = $envFile
$env:POSTGRES_HOST = ''
$env:DJANGO_CSRF_ORIGINS = "http://localhost:$Port,http://127.0.0.1:$Port"
$env:SPORTADMIN_BACKEND = "http://127.0.0.1:$backendPort"
$env:SPORTADMIN_DEMO_SQLITE = '1'
$env:DJANGO_ALLOWED_HOSTS = 'localhost,127.0.0.1'
$env:PUBLIC_LEADS_ENABLED = '1'
$env:PUBLIC_ANALYTICS_ENABLED = '1'
$env:DOCUMENTS_ENABLED = '1'
$env:MEDICAL_ENABLED = '0'
$env:DJANGO_DEBUG = '0'
$env:NEXT_TELEMETRY_DISABLED = '1'
$env:CONSENT_VERSION = 'demo-1'
$env:CLAMAV_HOST = ''
$env:YANDEX_METRIKA_TOKEN = ''
$env:YANDEX_DIRECT_TOKEN = ''
$initialized = Join-Path $runtime 'demo.initialized'
$database = Join-Path $backend 'demo.sqlite3'
$initial = -not (Test-Path -LiteralPath $initialized) -or -not (Test-Path -LiteralPath $database)
Push-Location $backend
try {
    & $pythonExe manage.py migrate --noinput
    if ($LASTEXITCODE -ne 0) { throw 'Database migration failed.' }
    if ($initial) {
        & $pythonExe manage.py seed_demo
        if ($LASTEXITCODE -ne 0) { throw 'Demo data setup failed.' }
        New-Item -ItemType File -Path $initialized -Force | Out-Null
    }
    else {
        & $pythonExe manage.py seed_demo --client-only
        if ($LASTEXITCODE -ne 0) { throw 'Demo client setup failed.' }
    }
} finally { Pop-Location }

$api = Start-Process -FilePath $pythonExe -ArgumentList @('-m','waitress','--listen=127.0.0.1:8010','--max-request-body-size=9437184','sportadmin.wsgi:application') -WorkingDirectory $backend -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runtime 'backend.out.log') -RedirectStandardError (Join-Path $runtime 'backend.err.log') -PassThru
$web = Start-Process -FilePath (Get-Command node).Source -ArgumentList @('node_modules/next/dist/bin/next','dev','--hostname','127.0.0.1','--port',"$Port") -WorkingDirectory $frontend -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runtime 'frontend.out.log') -RedirectStandardError (Join-Path $runtime 'frontend.err.log') -PassThru
$siteUrl = "http://localhost:$Port"
$ready = $false
try {
    for ($attempt = 0; $attempt -lt 40; $attempt++) {
        if ($api.HasExited -or $web.HasExited) { throw "Startup failed. See logs in $runtime" }
        try {
            $health = Invoke-RestMethod -Uri "$siteUrl/api/session" -TimeoutSec 3
            if ($health.demo -eq $true) { $ready = $true; break }
        } catch { Start-Sleep -Milliseconds 400 }
    }
    if (-not $ready) { throw "Startup timed out. See logs in $runtime" }
    Write-Host "SportAdmin: $siteUrl"
    Write-Host 'Keep this window open. Ctrl+C stops the servers.'
    while (-not $api.HasExited -and -not $web.HasExited) { Start-Sleep -Seconds 1 }
} finally {
    if (-not $web.HasExited) { taskkill.exe /PID $web.Id /T /F | Out-Null }
    if (-not $api.HasExited) { $api.Kill() }
}
