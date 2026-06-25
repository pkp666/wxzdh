@echo off
setlocal

set "WXZDH=%~dp0"
if "%WXZDH:~-1%"=="\" set "WXZDH=%WXZDH:~0,-1%"

title wxzdh console
echo.
echo [wxzdh] console
echo [wxzdh] Starts GPT2, wxzdh, and worker. It will not open Weixin.
echo [wxzdh] Please keep your logged-in Weixin chat window visible before pressing S.
echo.

echo [wxzdh] starting local services...
powershell -NoProfile -ExecutionPolicy Bypass -File "%WXZDH%\tools\start_services.ps1"

echo.
echo [wxzdh] entering monitor console.
echo [wxzdh] S=start worker, P=pause worker, R=refresh, Q=quit monitor.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%WXZDH%\tools\monitor.ps1"

endlocal
