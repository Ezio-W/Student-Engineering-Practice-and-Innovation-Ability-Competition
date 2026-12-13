# DCIM + SDN Digital Twin Console - Windows One-Click Launcher (Pure ASCII)
# Usage:
#   .\start.bat
#   powershell -ExecutionPolicy Bypass -File .\start.ps1 [-OpenBrowser] [-MininetUrl http://<VM_IP>:8090]
param(
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 5173,
    [string]$MininetUrl = "",
    [switch]$OpenBrowser
)

$ErrorActionPreference = "Stop"

$RootDir     = $PSScriptRoot
$VenvDir     = Join-Path $RootDir "backend\.venv"
$VenvPy      = Join-Path $VenvDir "Scripts\python.exe"
$ReqFile     = Join-Path $RootDir "backend\requirements.txt"
$BackendDir  = Join-Path $RootDir "digital-twin\backend"
$FrontendDir = Join-Path $RootDir "frontend"
$ViteBin     = Join-Path $FrontendDir "node_modules\vite\bin\vite.js"

function Find-SystemPython {
    $candidates = @()
    $pyLauncher = Get-Command py -ErrorAction SilentlyContinue
    if ($pyLauncher) {
        try {
            $resolved = & $pyLauncher.Source -3 -c "import sys; print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0 -and $resolved) {
                $candidates += $resolved.Trim()
            }
        } catch { }
    }
    foreach ($name in @("python", "python3")) {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($cmd) {
            $candidates += $cmd.Source
        }
    }
    foreach ($exe in $candidates) {
        if (-not $exe -or -not (Test-Path $exe)) { continue }
        # Skip Microsoft Store alias stubs that exit 9009 or fail --version
        try {
            $ver = & $exe -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null
            if ($LASTEXITCODE -eq 0 -and $ver -match '^\d+\.\d+$') {
                return $exe
            }
        } catch { }
    }
    return $null
}

function Get-PreferredLanIps {
    $ips = @()
    try {
        $addrs = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction Stop |
            Where-Object {
                $_.IPAddress -notlike "127.*" -and
                $_.IPAddress -notlike "169.254.*" -and
                $_.AddressState -eq "Preferred"
            } |
            Select-Object -ExpandProperty IPAddress -Unique
        if ($addrs) { $ips = @($addrs) }
    } catch { }

    if ($ips.Count -eq 0) {
        try {
            $ipconfigLines = ipconfig | Select-String -Pattern "IPv4.*:\s*([0-9]+\.[0-9]+\.[0-9]+\.[0-9]+)"
            foreach ($m in $ipconfigLines) {
                $ip = $m.Matches[0].Groups[1].Value
                if ($ip -notlike "127.*" -and $ip -notlike "169.254.*") {
                    $ips += $ip
                }
            }
        } catch { }
    }

    if ($ips.Count -eq 0) {
        return @("127.0.0.1")
    }

    $sorted = @(
        $ips | Where-Object { $_ -like "192.168.*" }
        $ips | Where-Object { $_ -like "10.*" }
        $ips | Where-Object { $_ -like "172.*" }
        $ips | Where-Object { $_ -notlike "192.168.*" -and $_ -notlike "10.*" -and $_ -notlike "172.*" }
    ) | Select-Object -Unique
    return $sorted
}

function Test-PortListening([int]$Port) {
    try {
        $conn = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
        return ($null -ne $conn)
    } catch {
        return $false
    }
}

Write-Host ""
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host " DCIM + SDN Digital Twin Console - Windows Startup" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Bootstrap Python virtual environment
if (-not (Test-Path $VenvPy)) {
    Write-Host "[1/4] Creating Python venv at backend\.venv ..." -ForegroundColor Yellow
    $SysPy = Find-SystemPython
    if (-not $SysPy) {
        Write-Host "[ERROR] Python 3.11+ not found on PATH. Install Python and retry." -ForegroundColor Red
        exit 1
    }
    Write-Host "      Using Python: $SysPy"
    & $SysPy -m venv $VenvDir
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $VenvPy)) {
        Write-Host "[ERROR] Failed to create virtual environment." -ForegroundColor Red
        exit 1
    }
    Write-Host "      Installing backend dependencies ..."
    & $VenvPy -m pip install -r $ReqFile
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] pip install failed. Check network or backend\requirements.txt." -ForegroundColor Red
        exit 1
    }
} else {
    Write-Host "[1/4] Checking Python venv dependencies ..." -ForegroundColor Green
    & $VenvPy -c "import fastapi, uvicorn, websockets, pydantic" 2>$null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "      Missing packages in venv, installing from backend\requirements.txt ..." -ForegroundColor Yellow
        & $VenvPy -m pip install -r $ReqFile
        if ($LASTEXITCODE -ne 0) {
            Write-Host "[ERROR] pip install failed." -ForegroundColor Red
            exit 1
        }
    }
}

# 2. Bootstrap Node.js / frontend dependencies
$NodeCmd = Get-Command node -ErrorAction SilentlyContinue
if (-not $NodeCmd) {
    Write-Host "[ERROR] Node.js not found on PATH. Install Node.js 18+ and retry." -ForegroundColor Red
    exit 1
}
$NodeExe = $NodeCmd.Source

if (-not (Test-Path $ViteBin)) {
    Write-Host "[2/4] Installing frontend dependencies in frontend\ ..." -ForegroundColor Yellow
    Push-Location $FrontendDir
    try {
        $PnpmCmd = Get-Command pnpm -ErrorAction SilentlyContinue
        if ($PnpmCmd) {
            & $PnpmCmd.Source install
        } else {
            & npm install
        }
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path $ViteBin)) {
            Write-Host "[ERROR] Frontend dependency install failed." -ForegroundColor Red
            exit 1
        }
    } finally {
        Pop-Location
    }
} else {
    Write-Host "[2/4] Frontend node_modules ready." -ForegroundColor Green
}

# 3. Port checks
Write-Host "[3/4] Checking ports ($BackendPort, $FrontendPort) ..." -ForegroundColor Green
if ($BackendPort -ne 8000) {
    Write-Host "      [WARN] Vite proxy in frontend\vite.config.ts targets 127.0.0.1:8000." -ForegroundColor Yellow
    Write-Host "             Using -BackendPort $BackendPort may break /api and /ws proxy unless updated." -ForegroundColor Yellow
}
if (Test-PortListening -Port $BackendPort) {
    Write-Host "      [WARN] Port $BackendPort is already in use. Backend may fail to bind." -ForegroundColor Yellow
}
if (Test-PortListening -Port $FrontendPort) {
    Write-Host "      [WARN] Port $FrontendPort is already in use. Vite may pick another port." -ForegroundColor Yellow
}

# 4. Launch Backend & Frontend
Write-Host "[4/4] Starting FastAPI backend (:$BackendPort) and Vite 3D UI (:$FrontendPort) ..." -ForegroundColor Green

$env:PYTHONPATH = $BackendDir
$env:DCN_PORT = "$BackendPort"
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONDONTWRITEBYTECODE = "1"
if ($MininetUrl) {
    $env:MININET_AGENT_URL = $MininetUrl
    Write-Host "      MININET_AGENT_URL=$MininetUrl"
}

$backendProc = $null
$frontendProc = $null

try {
    $backendProc = Start-Process -FilePath $VenvPy `
        -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "$BackendPort", "--log-level", "info") `
        -WorkingDirectory $BackendDir `
        -NoNewWindow -PassThru

    $frontendProc = Start-Process -FilePath $NodeExe `
        -ArgumentList @($ViteBin, "--host", "0.0.0.0", "--port", "$FrontendPort") `
        -WorkingDirectory $FrontendDir `
        -NoNewWindow -PassThru

    Start-Sleep -Seconds 2

    if ($backendProc.HasExited) {
        Write-Host "[ERROR] FastAPI backend exited early with code $($backendProc.ExitCode)." -ForegroundColor Red
        exit 1
    }
    if ($frontendProc.HasExited) {
        Write-Host "[ERROR] Vite frontend exited early with code $($frontendProc.ExitCode)." -ForegroundColor Red
        exit 1
    }

    $lanIps = Get-PreferredLanIps
    $primaryIp = $lanIps[0]

    Write-Host ""
    Write-Host "==========================================================" -ForegroundColor Green
    Write-Host " DCIM + SDN Digital Twin Console Ready" -ForegroundColor Green
    Write-Host "----------------------------------------------------------" -ForegroundColor Green
    Write-Host " 3D Big Screen (/twin):   http://localhost:$FrontendPort/twin"
    foreach ($ip in $lanIps) {
        Write-Host " iPad / Phone (/pad):     http://${ip}:$FrontendPort/pad"
    }
    Write-Host " Backend API / Swagger:   http://localhost:$BackendPort/docs"
    Write-Host "----------------------------------------------------------" -ForegroundColor Green
    Write-Host " If iPad cannot connect, allow port $FrontendPort in Windows Firewall (Admin PS):"
    Write-Host "   New-NetFirewallRule -DisplayName 'DCN Twin $FrontendPort' -Direction Inbound -Protocol TCP -LocalPort $FrontendPort -Action Allow -Profile Private"
    Write-Host "==========================================================" -ForegroundColor Green
    Write-Host "Press Ctrl+C to stop both services." -ForegroundColor Cyan

    if ($OpenBrowser) {
        Start-Process "http://localhost:$FrontendPort/twin" | Out-Null
    }

    while (-not $backendProc.HasExited -and -not $frontendProc.HasExited) {
        Start-Sleep -Milliseconds 400
    }

    if ($backendProc.HasExited) {
        Write-Host "[WARN] Backend process exited (code $($backendProc.ExitCode)). Stopping frontend ..." -ForegroundColor Yellow
    } elseif ($frontendProc.HasExited) {
        Write-Host "[WARN] Frontend process exited (code $($frontendProc.ExitCode)). Stopping backend ..." -ForegroundColor Yellow
    }
} finally {
    Write-Host ""
    Write-Host "Stopping DCIM + SDN Digital Twin services..." -ForegroundColor Yellow
    foreach ($proc in @($frontendProc, $backendProc)) {
        if ($proc -and -not $proc.HasExited) {
            try {
                Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
            } catch { }
        }
    }
}
