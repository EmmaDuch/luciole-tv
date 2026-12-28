@echo off
rem Luciole : installe ou met a jour le serveur sur ce PC (double-clic).
title Luciole - installation
if not exist "%~dp0windows\install.ps1" goto pasextrait
if not exist "%~dp0luciole\server.py" goto pasextrait
rem droits d'administrateur : sinon, on se relance en les demandant (fenetre de confirmation de Windows)
net session >nul 2>&1
if errorlevel 1 goto elever
set LUCIOLE_CMD=1
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0windows\install.ps1" %*
echo.
echo (Cette fenetre peut etre fermee.)
pause
exit /b

:elever
echo Demande des droits d'administrateur...
set "LUCIOLE_SELF=%~f0"
set "LUCIOLE_ARGS=%*"
powershell -NoProfile -Command "try { Start-Process -FilePath $env:ComSpec -ArgumentList ('/c \"\"' + $env:LUCIOLE_SELF + '\" ' + $env:LUCIOLE_ARGS + '\"') -Verb RunAs -ErrorAction Stop } catch { exit 1 }"
if errorlevel 1 goto refus
exit /b

:refus
echo.
echo Les droits d'administrateur ont ete refuses : l'installation ne peut pas continuer.
echo.
pause
exit /b 1

:pasextrait
echo.
echo Il manque des fichiers a cote de installer-windows.cmd.
echo.
echo Faites d'abord : clic droit sur le fichier .zip, puis "Extraire tout...".
echo Ouvrez ensuite le dossier extrait et double-cliquez sur installer-windows.cmd
echo (pas depuis l'apercu du .zip).
echo.
pause
exit /b 1
