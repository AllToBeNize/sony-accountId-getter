@echo off
chcp 65001 >nul
setlocal EnableExtensions
title PSN Account ID

echo.
echo  PSN Account ID - one-click helper
echo  ---------------------------------
echo.

where powershell >nul 2>nul
if not errorlevel 1 goto :runps

rem ---- fallback: Python ----
set "PY="
where py >nul 2>nul
if not errorlevel 1 set "PY=py -3"
if defined PY goto :runpy
where python >nul 2>nul
if not errorlevel 1 set "PY=python"
if defined PY goto :runpy

echo  [!] Neither PowerShell nor Python 3 was found.
echo      PowerShell ships with Windows; if it is missing, install Python 3.
echo.
pause
exit /b 1

:runps
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Script\psn-id.ps1"
goto :done

:runpy
%PY% "%~dp0Script\check_env.py"
if errorlevel 1 goto :fail
%PY% "%~dp0Script\psn-id-auto.py"
goto :done

:fail
echo.
echo  [!] Environment check failed. Fix the items above and retry.

:done
echo.
pause
