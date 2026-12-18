@echo off
rem Launch AC Car Studio WITH the Widebody & Body Kit tab turned on.
rem GENERATE then bakes the Widebody tab's settings into the new car's .kn5.
rem (The normal "AC Car Studio.bat" keeps widebody off and copies models raw.)
rem If Python is not on your PATH, edit the PY line below.

setlocal
rem --- run as administrator (re-launches itself elevated, keeping any dropped file) ---
net session >nul 2>&1
if %errorlevel% neq 0 (
    set "ELEV_ARGS=%*"
    powershell -NoProfile -Command "if ($env:ELEV_ARGS) { Start-Process -FilePath '%~f0' -ArgumentList $env:ELEV_ARGS -Verb RunAs } else { Start-Process -FilePath '%~f0' -Verb RunAs }"
    exit /b
)
cd /d "%~dp0"

set ACCS_WIDEBODY=1
set PY=pythonw
where pythonw >nul 2>nul || set PY=python
where python  >nul 2>nul || goto :nopython

start "" %PY% "%~dp0ac_skin_studio.py" %*
exit /b 0

:nopython
echo.
echo Python was not found on your PATH.
echo Install Python 3.9 or newer from https://www.python.org/downloads/
echo and tick "Add python.exe to PATH" during setup.
echo.
pause
exit /b 1
