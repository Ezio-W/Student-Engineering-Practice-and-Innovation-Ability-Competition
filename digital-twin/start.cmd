@echo off
rem ===========================================================================
rem  DCN Digital Twin - one-click launcher (pure ASCII: safe under any code page)
rem  Double-click to run. Default port 8000; auto-falls back to 8001, 8002 ...
rem  Stop: press Ctrl+C in this window, or just close the window.
rem ===========================================================================
setlocal enabledelayedexpansion
set "ROOT=%~dp0"
set "PORT=%~1"
if "%PORT%"=="" set "PORT=8000"

rem ---- 1. pick a free port ------------------------------------------------
set /a "TRIES=0"
:pickport
netstat -ano | findstr /C:":%PORT% " | findstr /C:"LISTENING" >nul
if errorlevel 1 goto :portok
set /a "PORT+=1"
set /a "TRIES+=1"
if %TRIES% lss 12 goto :pickport
echo [x] Ports 8000-8011 are all in use. Close the stray python.exe first.
pause
exit /b 1
:portok

rem ---- 2. locate a Python interpreter -------------------------------------
set "PY=%DIGITAL_TWIN_PYTHON%"
if not defined PY (
  set "CAND=%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
  if exist "!CAND!" set "PY=!CAND!"
)
if not defined PY (
  for /f "delims=" %%p in ('where python 2^>nul') do (
    if not defined PY set "PY=%%p"
  )
)
if not defined PY (
  where py >nul 2>nul && set "PY=py"
)
if not defined PY (
  echo [x] python.exe not found. Install Python 3.11+ or set DIGITAL_TWIN_PYTHON.
  pause
  exit /b 1
)

rem ---- 3. offline dependency self-check (normally skipped) ----------------
if not exist "%ROOT%_vendor\fastapi" (
  echo [*] Vendored deps missing, fetching once ^(needs internet^)...
  "%PY%" "%ROOT%tools\vendor.py" || goto :fail
)

set "PYTHONPATH=%ROOT%_vendor;%ROOT%backend"
set "PYTHONIOENCODING=utf-8"
set "PYTHONDONTWRITEBYTECODE=1"
set "DCN_PORT=%PORT%"

rem ---- 4. print the addresses ---------------------------------------------
echo ============================================================
echo   [1] Big screen (open on THIS laptop)
echo       http://127.0.0.1:%PORT%/twin
echo.
echo   [2] iPad / phone (same WiFi or hotspot as this laptop)
for /f "tokens=2 delims=:" %%i in ('ipconfig ^| findstr /c:"IPv4"') do (
  set "IP=%%i"
  set "IP=!IP: =!"
  echo       http://!IP!:%PORT%/pad
)
echo.
echo   Stop the server: Ctrl+C, or close this window.
echo ============================================================
echo.

cd /d "%ROOT%"
"%PY%" -m uvicorn app.main:app --host 0.0.0.0 --port %PORT% --log-level info
goto :eof

:fail
echo [x] Dependency bootstrap failed. Run manually: "%PY%" tools\vendor.py
pause
exit /b 1