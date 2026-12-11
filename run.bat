@echo off
setlocal EnableExtensions
cd /d "%~dp0"

REM Double-click this file. It finds Python, creates .venv, installs the
REM libraries, and opens StegoVault. Extra arguments are passed through:
REM   run.bat hide --cover cover.png --output hidden.png --message "..." --password "..." --format png
REM   run.bat reveal --image hidden.png --password "..."

call :find_python
if not defined PY call :install_python
if not defined PY (
  echo.
  echo Python 3.11 or later was not found, and it could not be installed automatically.
  echo Install it from https://www.python.org/downloads/windows/
  echo During setup, turn on "Add python.exe to PATH", then run this file again.
  pause
  exit /b 1
)

if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import sys" >nul 2>&1
  if errorlevel 1 (
    echo Recreating the local environment...
    rmdir /s /q ".venv"
  )
)

if not exist ".venv\Scripts\python.exe" (
  echo Creating a local environment...
  "%PY%" -m venv ".venv"
  if errorlevel 1 (
    echo Could not create .venv.
    pause
    exit /b 1
  )
)

set "VENV=%CD%\.venv\Scripts\python.exe"
"%VENV%" -c "import PIL, cryptography, customtkinter, numpy" >nul 2>&1
if errorlevel 1 (
  echo Installing dependencies. This can take a minute the first time...
  "%VENV%" -m pip install --upgrade pip
  "%VENV%" -m pip install -r "%~dp0requirements.txt"
  if errorlevel 1 goto :install_failed
)

"%VENV%" -m stegovault %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" pause
exit /b %RC%

:install_failed
echo.
echo The libraries could not be installed. Check the internet connection and run this file again.
pause
exit /b 1

:find_python
set "PY="
call :try_py_launcher
if defined PY exit /b 0
call :try_known_paths
if defined PY exit /b 0
call :try_python_on_path
exit /b 0

:try_py_launcher
where py >nul 2>&1
if errorlevel 1 exit /b 0
for %%V in (3.13 3.12 3.11) do (
  py -%%V -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
  if not errorlevel 1 (
    for /f "delims=" %%I in ('py -%%V -c "import sys; print(sys.executable)"') do (
      set "PY=%%I"
      goto :eof
    )
  )
)
exit /b 0

:try_known_paths
for %%P in (
  "%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
  "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
  "%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
  "%ProgramFiles%\Python313\python.exe"
  "%ProgramFiles%\Python312\python.exe"
  "%ProgramFiles%\Python311\python.exe"
) do (
  if exist "%%~P" (
    "%%~P" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
    if not errorlevel 1 (
      set "PY=%%~P"
      goto :eof
    )
  )
)
exit /b 0

:try_python_on_path
where python >nul 2>&1
if errorlevel 1 exit /b 0
for /f "delims=" %%I in ('where python') do (
  "%%I" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
  if not errorlevel 1 (
    set "PY=%%I"
    goto :eof
  )
)
exit /b 0

:install_python
where winget >nul 2>&1
if errorlevel 1 exit /b 0
echo Python 3.11 or later was not found.
echo Installing Python 3.12. This can take a few minutes the first time...
winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
call :find_python
exit /b 0
