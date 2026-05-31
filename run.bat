@echo off
setlocal

cd /d "%~dp0"

where python >nul 2>nul
if not errorlevel 1 (
    python garbled_deleter.py
    goto done
)

where py >nul 2>nul
if not errorlevel 1 (
    py -3 garbled_deleter.py
    goto done
)

echo Python was not found. Please install Python 3 or add it to PATH.
echo.
pause
exit /b 1

:done
set EXIT_CODE=%errorlevel%
echo.
pause
exit /b %EXIT_CODE%
