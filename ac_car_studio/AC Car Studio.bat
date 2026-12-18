@echo off
rem Launch AC Car Studio: AC Skin Color Studio and Widebody Lab OBJ in one
rem window.  It opens on the Paint & Livery tab; drop a .kn5 or .obj on this
rem file to open it on the Widebody & Body Kit tab instead.
rem Double-click this file.  If Python is not on your PATH, edit the line
rem below to point at your python.exe, for example:
rem     set PY="C:\Users\You\AppData\Local\Programs\Python\Python313\pythonw.exe"

setlocal
rem --- run as administrator (re-launches itself elevated, keeping any dropped file) ---
net session >nul 2>&1
if %errorlevel% neq 0 (
    set "ELEV_ARGS=%*"
    powershell -NoProfile -Command "if ($env:ELEV_ARGS) { Start-Process -FilePath '%~f0' -ArgumentList $env:ELEV_ARGS -Verb RunAs } else { Start-Process -FilePath '%~f0' -Verb RunAs }"
    exit /b
)
cd /d "%~dp0"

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
