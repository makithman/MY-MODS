@echo off
rem Mini Random Car Gen: one small window that builds a new car from any car
rem in your library - two paint colours (picked or random), your own PNG tiled
rem over the paint at the size and density you set, a staggered widebody and
rem coloured, resized flames.  RANDOMIZE ALL rolls every setting.
rem It runs AC Car Studio hidden behind it (the "show full studio" button
rem brings that window up).  The original cars are never changed.
rem If Python is not on your PATH, edit the PY line below.

setlocal
rem --- run as administrator (the cars are in Program Files) ---
net session >nul 2>&1
if %errorlevel% neq 0 (
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)
cd /d "%~dp0"

set PY=pythonw
where pythonw >nul 2>nul || set PY=python
where python  >nul 2>nul || goto :nopython

start "" %PY% "%~dp0mini_car_gen.py" %*
exit /b 0

:nopython
echo.
echo Python was not found on your PATH.
echo Install Python 3.9 or newer from https://www.python.org/downloads/
echo and tick "Add python.exe to PATH" during setup.
echo.
pause
exit /b 1
