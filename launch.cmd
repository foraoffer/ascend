@echo off
rem ============================================================
rem  ASCEND launcher - double click to put the card on desktop.
rem  Picks a python that actually has pywebview: that is what makes
rem  the card transparent / frameless / on top. Moving the folder
rem  will not break it (paths are resolved on every run).
rem  Pass --setup / --console / --both to change what opens.
rem ============================================================
setlocal
cd /d "%~dp0"

rem ---- 1) 让 pick_python.py 挑：优先装了 pywebview 的解释器 ----
set "RUN="
for /f "usebackq delims=" %%I in (`python "%~dp0tools\pick_python.py" 2^>nul`) do if not defined RUN set "RUN=%%I"
if not defined RUN for /f "usebackq delims=" %%I in (`py "%~dp0tools\pick_python.py" 2^>nul`) do if not defined RUN set "RUN=%%I"

if defined RUN if exist "%RUN%" (
  start "ASCEND" "%RUN%" "%~dp0system.py" %*
  exit /b 0
)

rem ---- 2) 退路：直接找 pythonw / python ----
set "PYW="
for /f "delims=" %%I in ('where pythonw.exe 2^>nul') do if not defined PYW set "PYW=%%I"
if defined PYW (
  start "ASCEND" "%PYW%" "%~dp0system.py" %*
  exit /b 0
)
set "PY="
for /f "delims=" %%I in ('where python.exe 2^>nul') do if not defined PY set "PY=%%I"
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
