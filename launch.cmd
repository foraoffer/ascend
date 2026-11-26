@echo off
rem ============================================================
rem  ASCEND launcher - double click to put the card on desktop.
rem  Finds python by itself, so moving the folder will not break it.
rem  Pass --setup / --console / --both to change what opens.
rem ============================================================
setlocal
cd /d "%~dp0"

set "PYW="
for /f "delims=" %%I in ('where pythonw.exe 2^>nul') do if not defined PYW set "PYW=%%I"
set "PY="
for /f "delims=" %%I in ('where python.exe 2^>nul') do if not defined PY set "PY=%%I"

if defined PYW (
  start "ASCEND" "%PYW%" "%~dp0system.py" %*
  exit /b 0
)
if defined PY (
  start "ASCEND" /min "%PY%" "%~dp0system.py" %*
  exit /b 0
)

echo.
echo   Python not found.
echo   Install Python 3.8+ first:  https://www.python.org/downloads/
echo   Then run:  pip install pywebview
echo.
pause
exit /b 1
