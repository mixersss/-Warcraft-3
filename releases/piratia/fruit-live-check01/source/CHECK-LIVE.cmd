@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
 python check_live.py
) else (
 py -3 check_live.py
)
pause
