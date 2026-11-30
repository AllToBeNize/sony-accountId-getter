@echo off
chcp 65001 >nul
setlocal EnableExtensions
title PSN Account ID

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo.
  echo  [!] Python 3 not found.
  echo      Install it from https://www.python.org/downloads/
  echo      and tick "Add python.exe to PATH".
  echo.
  pause
  exit /b 1
)

echo.
echo  PSN Account ID - one-click helper
echo  ---------------------------------
echo.

%PY% "%~dp0Script\check_env.py"
if errorlevel 1 (
  echo  [!] Environment check failed. Fix the items above and retry.
  echo.
  pause
  exit /b 1
)

echo  A browser window will open. Sign in once.
echo  The tool grabs the redirect code by itself.
echo.

%PY% "%~dp0Script\psn-id-auto.py"
if errorlevel 1 (
  echo.
  echo  [!] Failed. Fallback: run Script\psn-id-history.py in a terminal
  echo      and open the printed URL in your own browser.
)
echo.
pause
