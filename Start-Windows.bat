@echo off
setlocal
pushd "%~dp0" || (
  echo Could not access the Save Vault folder.
  pause
  exit /b 1
)
where py >nul 2>nul
if errorlevel 1 (
  python "%CD%\launch.py" %*
) else (
  py -3 "%CD%\launch.py" %*
)
set "RC=%ERRORLEVEL%"
popd
if not "%RC%"=="0" echo Save Vault stopped with exit code %RC%.
pause
exit /b %RC%
