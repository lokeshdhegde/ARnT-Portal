@echo off
title ARTPortal - Setup
color 0B

echo ====================================================================
echo  Academic Records and Transcript Portal (ARTPortal)
echo  Dependency Installer ^& Project Builder
echo ====================================================================
echo.

set "ROOT_DIR=%~dp0"
if "%ROOT_DIR:~-1%"=="\" set "ROOT_DIR=%ROOT_DIR:~0,-1%"

if not exist "%ROOT_DIR%\.env" (
    copy "%ROOT_DIR%\.env.example" "%ROOT_DIR%\.env" >nul
    echo Created .env from .env.example ^(API keys and settings go there^).
)

echo [1/2] Setting up Python Virtual Environment ^& Installing Dependencies...
cd /d "%ROOT_DIR%\apps\api"
python -m uv --version >nul 2>&1
if errorlevel 1 (
    echo Installing uv, the Python package installer...
    python -m pip install uv
    if errorlevel 1 goto failed
)
if not exist "venv\Scripts\python.exe" (
    echo Creating python virtual environment in apps\api\venv...
    python -m venv venv
    if errorlevel 1 goto failed
)
python -m uv pip install --python venv\Scripts\python.exe -r pyproject.toml
if errorlevel 1 goto failed
echo Python dependencies installed successfully.

echo.
echo Installing local Infosys signature verifier...
call npm ci --prefix "%ROOT_DIR%\apps\api\qr-verifier"
if errorlevel 1 goto failed

echo [2/2] Installing Web Portal Dependencies ^& Building Next.js...
cd /d "%ROOT_DIR%\apps\web"
call npm install
if errorlevel 1 goto failed
call npm run build
if errorlevel 1 goto failed
echo Next.js web application built successfully.

echo.
echo ====================================================================
echo  Setup completed successfully!
echo  You can now run "run.bat" to start all services.
echo ====================================================================
echo.
pause
exit /b 0

:failed
echo.
echo [!] Installation stopped: the step above failed. Fix the error shown and run setup.bat again.
echo.
pause
exit /b 1
