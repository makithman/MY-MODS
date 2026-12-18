@echo off
setlocal
rem Two ways to use this:
rem   1. Drag a car folder (or its data folder) onto this file's icon.
rem   2. Double-click this file, drag a car folder into the window, press Enter.
rem Options (--dry-run, --no-gearing, --restore) work with way 1 from a command prompt.
if "%~1"=="" goto ask
python "%~dp0apply_drift_mod.py" %*
pause
exit /b

:ask
echo.
set "CARPATH="
set /p "CARPATH=Drag a car folder or its data folder here and press Enter (just Enter to quit): "
if not defined CARPATH exit /b
set "CARPATH=%CARPATH:"=%"
python "%~dp0apply_drift_mod.py" "%CARPATH%"
goto ask
