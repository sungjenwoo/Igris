@echo off
title Igris
cd /d "%~dp0"
if not exist "%~dp0start.py" goto nozip
set "PY=py -3"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul
if not errorlevel 1 goto go
set "PY=python"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul
if not errorlevel 1 goto go

echo Igris needs Python 3.10 or newer, and I did not find it on this laptop.
echo.
choice /m "Shall I install Python 3.13 for you now"
if errorlevel 2 goto manual
winget install -e --id Python.Python.3.13 --scope user
if errorlevel 1 goto manual
echo.
echo Python is installed. Please close this window and open Igris.bat once more.
pause
exit /b 0

:manual
echo Please install Python from https://www.python.org/downloads/ and open Igris.bat again.
pause
exit /b 1

:nozip
echo Please take Igris out of the ZIP first: right-click the ZIP, then choose Extract All.
pause
exit /b 1

:go
echo Waking the house of Igris...
%PY% "%~dp0start.py" --launch %*
if errorlevel 1 goto failed
exit /b 0

:failed
if not defined CI pause
exit /b 1
