@echo off
setlocal
if defined FINANCE_WORKBENCH_ROOT (
  set "WORKBENCH_ROOT=%FINANCE_WORKBENCH_ROOT%"
) else (
  for %%I in ("%~dp0.") do set "WORKBENCH_ROOT=%%~fI"
)
if not exist "%WORKBENCH_ROOT%\start-structure.bat" (
  echo Workbench not found at "%WORKBENCH_ROOT%".
  echo Set FINANCE_WORKBENCH_ROOT to the repository location and retry.
  exit /b 1
)
start "Market Structure MCP - port 8765" cmd.exe /k call "%WORKBENCH_ROOT%\start-structure.bat"
start "Portfolio Analytics Web UI - port 8785" cmd.exe /k call "%WORKBENCH_ROOT%\start-portfolio.bat"
echo Started both applications in separate windows.
exit /b 0
