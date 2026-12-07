@echo off
rem One file between a folder of captures and a deck. Drag a run_*.yml onto this file,
rem or double-click it to build the samples. The environment is made the first time and
rem reused after that, so there is no pip step for whoever runs the reports.
setlocal
cd /d "%~dp0"

where python >nul 2>&1
if errorlevel 1 (
    echo Python was not found.
    echo.
    echo Install Python 3.11 or newer from python.org, ticking "Add python.exe to PATH",
    echo then run this file again.
    goto :stop
)

if not exist ".venv\Scripts\python.exe" (
    echo First run: setting up Python packages. This takes a minute, once.
    python -m venv .venv
    if errorlevel 1 goto :stop
    ".venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -r requirements.txt
    if errorlevel 1 goto :stop
    echo Setup done.
    echo.
)

".venv\Scripts\python.exe" main.py %*
if errorlevel 1 goto :stop

echo.
echo Finished. The deck is named above, under output\.

:stop
echo.
pause
