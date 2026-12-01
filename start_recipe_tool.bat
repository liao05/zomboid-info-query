@echo off
setlocal
cd /d "%~dp0"
where py.exe >nul 2>nul
if errorlevel 1 goto use_python
py.exe -3 "%~dp0launch_recipe_tool.py"
goto done
:use_python
where python.exe >nul 2>nul
if errorlevel 1 goto missing_python
python.exe "%~dp0launch_recipe_tool.py"
goto done
:missing_python
echo Python 3 was not found. Please install Python 3.
pause
exit /b 1
:done
if errorlevel 1 (
  echo Startup failed. See logs\startup.log for details.
  pause
  exit /b 1
)
endlocal
