@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0create_shortcut.ps1"
if errorlevel 1 (
    echo.
    echo Failed to create the shortcut.
    pause
    exit /b 1
)
echo.
echo Shortcut created on the current user's Desktop.
pause
endlocal
