@echo off
REM ==========================================================================
REM run_sync.bat  -  Wrapper para Windows Task Scheduler.
REM   - Usa %~dp0 como cwd asi es portable si mueves el proyecto.
REM   - Usa la ruta absoluta al python.exe global (Task Scheduler puede
REM     arrancar con PATH distinto al tuyo).
REM   - Appendea a data\scheduler.log con timestamp de inicio y exit code,
REM     ademas del sulg_sync.log que ya escribe Python.
REM ==========================================================================

setlocal
set "PROJECT_DIR=%~dp0"
set "PY=C:\Users\Javo\AppData\Local\Programs\Python\Python314\python.exe"
set "LOG=%PROJECT_DIR%data\scheduler.log"

if not exist "%PROJECT_DIR%data" mkdir "%PROJECT_DIR%data"

echo ============================================================ >> "%LOG%"
echo [%date% %time%] Iniciando sync (run_sync.bat) >> "%LOG%"

cd /d "%PROJECT_DIR%"
"%PY%" sulg_sync.py >> "%LOG%" 2>&1
set "CODE=%ERRORLEVEL%"

echo [%date% %time%] Sync finalizado (exit %CODE%) >> "%LOG%"
echo. >> "%LOG%"

exit /b %CODE%
