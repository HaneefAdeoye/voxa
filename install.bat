@echo off
setlocal
cd /d "%~dp0"

echo Starting Voxa installer...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
set "EXITCODE=%ERRORLEVEL%"

echo.
if not "%EXITCODE%"=="0" (
  echo Install failed with exit code %EXITCODE%. Review the messages above.
) else (
  echo Install finished. Run start.bat to launch Voxa.
)
pause
exit /b %EXITCODE%
