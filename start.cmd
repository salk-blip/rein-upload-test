@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
    if errorlevel 1 goto fail
)
if not exist ".venv\course-dependencies-v2.ok" (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto fail
    type nul > ".venv\course-dependencies-v2.ok"
)
if not exist "dist\index.html" (
    call npm ci
    if errorlevel 1 goto fail
    call npm run build
    if errorlevel 1 goto fail
)
echo Open http://127.0.0.1:8000 in your browser.
".venv\Scripts\python.exe" -m uvicorn server.app:app --host 127.0.0.1 --port 8000
if errorlevel 1 goto fail
exit /b 0
:fail
echo Startup failed. Check the output and README.md.
pause
exit /b 1
