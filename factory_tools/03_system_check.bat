@echo off
cd /d "%~dp0.."
title Insect Vision System - System Check

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Not installed. Run 01_setup.bat first.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -m insect_frass_vision.factory --config configs\factory.yaml --check-only
echo.
if errorlevel 1 (
    echo System check failed. Review the message above.
) else (
    echo System check passed. The system is ready to start.
)
pause
