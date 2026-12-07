@echo off
setlocal
set "ALUMINA_PYTHON=%~dp0..\foundry-dashboard\.venv\Scripts\python.exe"
if not exist "%ALUMINA_PYTHON%" (
    echo Run Setup-Alumina.bat from the repository root first.
    if "%~1"=="" pause
    exit /b 1
)
"%ALUMINA_PYTHON%" "%~dp0launch.py" %*
set "ALUMINA_EXIT=%errorlevel%"
if not "%ALUMINA_EXIT%"=="0" if "%~1"=="" pause
exit /b %ALUMINA_EXIT%
