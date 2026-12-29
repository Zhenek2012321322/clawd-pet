@echo off
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" "%~dp0start.pyw" %*
    exit /b 0
)

where pythonw >nul 2>&1
if %errorlevel%==0 (
    start "" pythonw "%~dp0start.pyw" %*
    exit /b 0
)

where pyw >nul 2>&1
if %errorlevel%==0 (
    start "" pyw "%~dp0start.pyw" %*
    exit /b 0
)

start "" python "%~dp0main.py" %*
endlocal
