@echo off
cd /d "%~dp0.."
title Insect Vision System - Setup

echo ========================================
echo Insect Vision System - First-time Setup
echo ========================================
echo.

where py >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python launcher py.exe was not found.
    echo Install 64-bit Python 3.12 and select "Add Python to PATH".
    pause
    exit /b 1
)

py -3.12 --version >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python 3.12 was not found.
    echo Install 64-bit Python 3.12 and try again.
    pause
    exit /b 1
)

if not exist "models\best.pt" (
    echo [ERROR] models\best.pt is missing. Copy the model file again.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Creating Python virtual environment...
    py -3.12 -m venv .venv
    if errorlevel 1 goto :failed
) else (
    echo [1/4] Existing virtual environment found.
)

echo [2/4] Updating installation tools...
".venv\Scripts\python.exe" -m pip install --upgrade pip setuptools wheel
if errorlevel 1 goto :failed

echo [3/4] Installing dependencies. This may take some time...
".venv\Scripts\python.exe" -m pip install -r requirements-lock.txt
if errorlevel 1 goto :failed
".venv\Scripts\python.exe" -m pip install -e . --no-deps
if errorlevel 1 goto :failed

echo [4/4] Running automatic tests...
".venv\Scripts\python.exe" -m pytest -q
if errorlevel 1 goto :failed

echo.
echo [OK] Installation and tests completed.
echo Next, double-click 02_camera_check.bat.
pause
exit /b 0

:failed
echo.
echo [ERROR] Installation failed. Check the network, disk space, and README.
pause
exit /b 1
