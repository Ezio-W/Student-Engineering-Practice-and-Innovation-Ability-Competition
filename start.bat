@echo off
rem ============================================================================
rem  DCIM + SDN Digital Twin Console - Windows Quick Launcher (Pure ASCII)
rem  Double-click to start both FastAPI backend (:8000) and Vite 3D UI (:5173).
rem ============================================================================
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
set "EXIT_CODE=%ERRORLEVEL%"
if not "%EXIT_CODE%"=="0" (
    echo.
    echo [ERROR] Launcher exited with code %EXIT_CODE%.
    pause
)
exit /b %EXIT_CODE%
