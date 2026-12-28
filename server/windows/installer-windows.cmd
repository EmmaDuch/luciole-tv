@echo off
rem Luciole: installs or updates the server on this PC (double-click). / installe ou met a jour le serveur.
title Luciole - installation
if not exist "%~dp0windows\install.ps1" goto pasextrait
if not exist "%~dp0luciole\server.py" goto pasextrait
rem droits d'administrateur : sinon, on se relance en les demandant (fenetre de confirmation de Windows)
net session >nul 2>&1
if errorlevel 1 goto elever
set LUCIOLE_CMD=1
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0windows\install.ps1" %*
echo.
echo (This window can be closed. / Cette fenetre peut etre fermee.)
pause
exit /b

:elever
echo Asking for administrator rights... / Demande des droits d'administrateur...
set "LUCIOLE_SELF=%~f0"
set "LUCIOLE_ARGS=%*"
powershell -NoProfile -Command "try { Start-Process -FilePath $env:ComSpec -ArgumentList ('/c \"\"' + $env:LUCIOLE_SELF + '\" ' + $env:LUCIOLE_ARGS + '\"') -Verb RunAs -ErrorAction Stop } catch { exit 1 }"
if errorlevel 1 goto refus
exit /b

:refus
echo.
echo Administrator rights were refused: the installation cannot go on.
echo Les droits d'administrateur ont ete refuses : l'installation ne peut pas continuer.
echo.
pause
exit /b 1

:pasextrait
echo.
echo Files are missing next to installer-windows.cmd.
echo First: right-click the .zip file, then "Extract All...".
echo Then open the extracted folder and double-click installer-windows.cmd
echo (not from the .zip preview).
echo.
echo Il manque des fichiers a cote de installer-windows.cmd.
echo Faites d'abord : clic droit sur le fichier .zip, puis "Extraire tout...".
echo Ouvrez ensuite le dossier extrait et double-cliquez sur installer-windows.cmd
echo (pas depuis l'apercu du .zip).
echo.
pause
exit /b 1
