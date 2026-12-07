@echo off
setlocal
set "ALUMINA_SETUP=%~dp0alumina-dashboard\setup.py"
set "ALUMINA_PYTHON=%~dp0foundry-dashboard\.venv\Scripts\python.exe"

if exist "%ALUMINA_PYTHON%" (
    "%ALUMINA_PYTHON%" --version >nul 2>&1
    if not errorlevel 1 goto installed
)
py -3.12 --version >nul 2>&1
if not errorlevel 1 goto py_launcher
python --version >nul 2>&1
if not errorlevel 1 goto python_path
echo Python 3.12 is required. Install it, then run Setup-Alumina.bat again.
set "ALUMINA_EXIT=1"
goto done

:installed
"%ALUMINA_PYTHON%" "%ALUMINA_SETUP%" %*
goto capture

:py_launcher
py -3.12 "%ALUMINA_SETUP%" %*
goto capture

:python_path
python "%ALUMINA_SETUP%" %*

:capture
set "ALUMINA_EXIT=%errorlevel%"

:done
if "%~1"=="" pause
exit /b %ALUMINA_EXIT%
