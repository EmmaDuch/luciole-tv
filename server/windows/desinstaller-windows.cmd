@echo off
rem Luciole: removes the server. "desinstaller-windows.cmd all" also deletes settings and database.
rem Luciole : retire le serveur. "desinstaller-windows.cmd tout" efface aussi reglages et base.
title Luciole - desinstallation
net session >nul 2>&1
if errorlevel 1 goto elever
set LUCIOLE_CMD=1
set "LUCIOLE_OPT=-Desinstaller"
if /i "%~1"=="tout" set "LUCIOLE_OPT=-Desinstaller -Tout"
if /i "%~1"=="all" set "LUCIOLE_OPT=-Desinstaller -Tout"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0windows\install.ps1" %LUCIOLE_OPT%
echo.
pause
exit /b

:elever
set "LUCIOLE_SELF=%~f0"
set "LUCIOLE_ARGS=%*"
powershell -NoProfile -Command "try { Start-Process -FilePath $env:ComSpec -ArgumentList ('/c \"\"' + $env:LUCIOLE_SELF + '\" ' + $env:LUCIOLE_ARGS + '\"') -Verb RunAs -ErrorAction Stop } catch { exit 1 }"
exit /b
