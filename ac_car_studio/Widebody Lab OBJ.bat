@echo off
rem Launch AC Car Studio on its Widebody & Body Kit tab (Widebody Lab OBJ).
rem Drop a .kn5 or .obj on this file to open it there.  To open the lab on
rem its own, run this file with --standalone.
rem Double-click this file.  If Python is not on your PATH, edit the line
rem below to point at your python.exe, for example:
rem     set PY="C:\Users\You\AppData\Local\Programs\Python\Python313\pythonw.exe"

setlocal
cd /d "%~dp0"

set PY=pythonw
where pythonw >nul 2>nul || set PY=python
where python  >nul 2>nul || goto :nopython

start "" %PY% "%~dp0widebody_lab_obj.py" %*
exit /b 0

:nopython
echo.
echo Python was not found on your PATH.
echo Install Python 3.9 or newer from https://www.python.org/downloads/
echo and tick "Add python.exe to PATH" during setup.
echo.
pause
exit /b 1
