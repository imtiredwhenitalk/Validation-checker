@echo off
setlocal
cd /d "%~dp0"

if "%~1"=="" (
  echo Usage: check_timeweb.bat ^<1^|2^|3^|4^|all^|path-to-file^> [extra args...]
  echo.
  echo Examples:
  echo   check_timeweb.bat 1 --check-imap --only-valid
  echo   check_timeweb.bat 2 --check-pop3 --only-valid
  echo   check_timeweb.bat 3 --check-imap --check-pop3 --only-valid
  echo.
  echo If no extra args are given, defaults to: --check-imap --only-valid
  exit /b 1
)

set "PART=%~1"
shift

set "FILE="
echo %PART%| findstr /r "^[0-9][0-9]*$" >nul
if %errorlevel%==0 (
  set "FILE=emails\timeweb_chunks\timeweb_part%PART%.txt"
) else if /I "%PART%"=="all" (
  set "FILE=emails\timeweb.txt"
) else (
  set "FILE=%PART%"
)

if not exist "%FILE%" (
  echo File not found: %FILE%
  exit /b 1
)

set "EXTRA="
if "%~1"=="" (
  set "EXTRA=--check-imap --only-valid"
) else (
  :collect
  if "%~1"=="" goto done
  set "EXTRA=%EXTRA% %1"
  shift
  goto collect
)
:done

set "PYTHON_BIN=python"
if exist ".venv\Scripts\python.exe" set "PYTHON_BIN=.venv\Scripts\python.exe"

echo ==> Checking: %FILE%
echo ==> Python:   %PYTHON_BIN%
echo ==> Args:     %EXTRA%
echo.
%PYTHON_BIN% -m application.main --file "%FILE%" --service timeweb %EXTRA%
