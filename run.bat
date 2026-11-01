@echo off
title ARTPortal - Master Launcher
color 0A

echo ====================================================================
echo  Academic Records and Transcript Portal (ARTPortal)
echo  Master Launcher - Starting the API (with its blockchain) and the Web Portal
echo ====================================================================
echo.

set "ROOT_DIR=%~dp0"
if "%ROOT_DIR:~-1%"=="\" set "ROOT_DIR=%ROOT_DIR:~0,-1%"
set "PYTHON=%ROOT_DIR%\apps\api\venv\Scripts\python.exe"

echo [*] Terminating any stale background services on ports 5000, 3000...
powershell -Command "foreach ($port in @(5000, 3000)) { $p = Get-NetTCPConnection -LocalPort $port -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique; foreach ($pidVal in $p) { if ($pidVal -gt 0) { Stop-Process -Id $pidVal -Force -ErrorAction SilentlyContinue } } }" >nul 2>&1
timeout /t 1 /nobreak >nul

echo [1/3] Preparing services...
cd /d "%ROOT_DIR%"

echo.
echo [2/3] Starting Python Backend API, OCR Engine ^& Blockchain (Port 5000)...
start "ARTPortal - Backend API" /d "%ROOT_DIR%\apps\api" cmd /k venv\Scripts\python.exe -m uvicorn main:app --host 0.0.0.0 --port 5000
echo Waiting for the API (it opens its blockchain from var\chain)...
call :wait_for http://127.0.0.1:5000/health 90

echo.
echo [3/3] Starting Next.js Web Portal (Port 3000)...
start "ARTPortal - Next.js Web Portal" /d "%ROOT_DIR%\apps\web" cmd /k npm run dev
echo Waiting for the web portal...
call :wait_for http://localhost:3000 90

pushd "%ROOT_DIR%\apps\api"
for /f "delims=" %%a in ('venv\Scripts\python.exe -c "from settings import lan_ip; print(lan_ip())"') do set "LAN_IP=%%a"
popd

echo.
echo ====================================================================
echo  All ARTPortal Services are Running!
echo ====================================================================
echo  - Next.js Web Portal:       http://localhost:3000
echo  - On a phone (same Wi-Fi):  http://%LAN_IP%:3000
echo  - Verifier Cockpit:         http://localhost:3000/verifier
echo  - Backend API:              http://127.0.0.1:5000  (docs: /docs)
echo  - Blockchain:               inside the API (py-evm), blocks kept in var\chain
echo  - Sample Certificates:      samples folder of the project
echo ====================================================================
echo.

start http://localhost:3000

echo Press any key to close this launcher window (services will stay running in background).
echo To stop them: the red Stop button in the web UI, or close their two windows.
pause >nul
exit /b 0

:wait_for
for /l %%i in (1,1,%2) do (
    curl -s -o nul %1 && exit /b 0
    timeout /t 1 /nobreak >nul
)
echo [!] %1 did not respond within %2 seconds; check its window for errors.
exit /b 1
