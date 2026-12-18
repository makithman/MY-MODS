@echo off
rem Launch AC Car Studio on its Paint & Livery tab (AC Skin Color Studio).
rem The Widebody & Body Kit tab is in the same window.  To open the skin
rem studio on its own, run this file with --standalone.
rem Double-click this file.  If Python is not on your PATH, edit the line
rem below to point at your python.exe, for example:
rem     set PY="C:\Users\You\AppData\Local\Programs\Python\Python313\pythonw.exe"

setlocal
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
