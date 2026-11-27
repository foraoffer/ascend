@echo off
rem ASCII-only launcher. All Chinese text lives in tools\publish.ps1
rem (cmd parses .cmd in the ANSI code page; some UTF-8 Chinese bytes end in 0x7C '|'
rem  and would split a line into two commands)
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\publish.ps1"
