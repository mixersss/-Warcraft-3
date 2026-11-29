@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Проверка папок GameServer. Запускать или выключать сервер не требуется.
echo Если сервер выключен, выбери его GameServer.exe в появившемся окне.
where py >nul 2>nul
if errorlevel 1 goto use_python
py -3 "%~dp0diagnose_loot.py"
goto done
:use_python
python "%~dp0diagnose_loot.py"
:done
echo.
pause
