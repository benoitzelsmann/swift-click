@echo off
rem Build, test and install Swift Click locally (unsigned), then start it.
rem Result: dist\install-local.status (OK or FAILED) and dist\install-local.log
setlocal
cd /d "%~dp0..\.."
if not exist dist mkdir dist
echo RUNNING> dist\install-local.status
echo === %date% %time% Build and tests === > dist\install-local.log
powershell -NoProfile -ExecutionPolicy Bypass -File release\windows\build.ps1 -Installer >> dist\install-local.log 2>&1
if errorlevel 1 goto failed
set /p VER=<VERSION
for /f "tokens=* delims= " %%v in ("%VER%") do set VER=%%v
echo === Installing %VER% === >> dist\install-local.log
"dist\SwiftClick-%VER%-Setup.exe" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /LOG="dist\install-local-setup.log"
if errorlevel 1 goto failed
start "" "%LOCALAPPDATA%\Programs\Swift Click\SwiftClick.exe"
echo OK %VER%> dist\install-local.status
echo === Installed and started %VER% === >> dist\install-local.log
exit /b 0
:failed
echo FAILED> dist\install-local.status
echo.
echo Build or installation failed. See dist\install-local.log
type dist\install-local.log | more
pause
exit /b 1
