@echo off
setlocal
if defined FINANCE_WORKBENCH_ROOT (
  set "WORKBENCH_ROOT=%FINANCE_WORKBENCH_ROOT%"
) else (
  set "WORKBENCH_ROOT=D:\STRUCTURAL EVALUATION ENGINE"
)
if not exist "%WORKBENCH_ROOT%\scripts\windows\supervise-app.ps1" (
  echo Workbench not found at "%WORKBENCH_ROOT%".
  echo Set FINANCE_WORKBENCH_ROOT to the repository location and retry.
  exit /b 1
)
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%WORKBENCH_ROOT%\scripts\windows\supervise-app.ps1" -Product structure -ProjectRoot "%WORKBENCH_ROOT%"
exit /b %ERRORLEVEL%
