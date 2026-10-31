@echo off
cd /d "%~dp0.."
title Insect Vision System - Camera Check

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Not installed. Run 01_setup.bat first.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -m insect_frass_vision.factory --config configs\factory.yaml --camera-only
echo.
if errorlevel 1 (
    echo Camera check failed. Review the message above.
) else (
    echo Camera check passed.
)
pause
