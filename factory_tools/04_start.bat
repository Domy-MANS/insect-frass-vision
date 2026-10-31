@echo off
cd /d "%~dp0.."
title Insect Vision System

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Not installed. Run 01_setup.bat first.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -m insect_frass_vision.factory --config configs\factory.yaml
echo.
echo The program has exited. If an error is shown, check README.md.
pause
