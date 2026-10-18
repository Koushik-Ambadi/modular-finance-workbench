@echo off
setlocal

echo ======================================
echo Cleaning Python project...
echo %~dp0
echo ======================================
echo.

REM Remove all __pycache__ directories
for /d /r "%~dp0" %%D in (__pycache__) do (
    if exist "%%D" (
        echo Removing %%D
        rd /s /q "%%D"
    )
)

REM Remove cache directories
for /d /r "%~dp0" %%D in (.pytest_cache .mypy_cache .ruff_cache htmlcov) do (
    if exist "%%D" (
        echo Removing %%D
        rd /s /q "%%D"
    )
)

REM Remove Python compiled files
del /s /q "%~dp0*.pyc" >nul 2>&1
del /s /q "%~dp0*.pyo" >nul 2>&1

REM Remove coverage files
del /s /q "%~dp0.coverage" >nul 2>&1
del /s /q "%~dp0coverage.xml" >nul 2>&1

echo.
echo ======================================
echo Cleanup complete.
echo ======================================
pause