@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
echo Закрой Game.exe. Сервер и ботов останавливать не требуется.
echo Для клиента в Program Files запусти этот файл от имени администратора.
where py >nul 2>&1
if errorlevel 1 goto use_python
py -3 fix_gem_descriptions.py --apply
goto done
:use_python
python fix_gem_descriptions.py --apply
:done
pause
