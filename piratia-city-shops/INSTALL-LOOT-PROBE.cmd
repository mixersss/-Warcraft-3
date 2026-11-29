@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Останови все GameServer и ботов. Затем выбери рабочий GameServer.exe.
where py >nul 2>nul
if errorlevel 1 goto use_python
py -3 "%~dp0install_loot_probe.py" --apply
goto done
:use_python
python "%~dp0install_loot_probe.py" --apply
:done
echo.
pause
