# One-click launcher: local _vendor dependencies, no pip, no admin rights.
#   .\run.ps1            -> http://<lan-ip>:8000/twin   (iPad: /pad)
#   .\run.ps1 -Port 8010
param(
    [int]$Port = 8000,
    [string]$Python = ""
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot

if (-not $Python) { $Python = $env:DIGITAL_TWIN_PYTHON }

if (-not $Python) {
    $cands = @(
        (Join-Path $env:USERPROFILE '.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'),
        'C:\Python312\python.exe',
        'C:\Python311\python.exe'
    )
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { $cands += $cmd.Source }
    $cmd = Get-Command py -ErrorAction SilentlyContinue
    foreach ($c in $cands) { if ($c -and (Test-Path $c)) { $Python = $c; break } }
}

if (-not $Python) {
    Write-Host 'python.exe not found. Set $env:DIGITAL_TWIN_PYTHON to your interpreter.' -ForegroundColor Red
    exit 1
}

if (-not (Test-Path (Join-Path $root '_vendor\fastapi'))) {
    Write-Host 'vendored deps missing, running tools\vendor.py (needs one-time network)...'
    & $Python (Join-Path $root 'tools\vendor.py')
}

$env:PYTHONPATH = "$root\_vendor;$root\backend"
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONDONTWRITEBYTECODE = '1'

Write-Host "python : $Python"
Write-Host "port   : $Port"
try {
    Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction Stop | Out-Null
    Write-Host "WARN: port $Port already in use, try -Port 8010" -ForegroundColor Yellow
} catch { }

& $Python -m uvicorn app.main:app --host 0.0.0.0 --port $Port --log-level info