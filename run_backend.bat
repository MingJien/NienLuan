@echo off
setlocal
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
cd /d "%~dp0"

if exist ".env" (
  findstr /B /I /C:"POSTGRES_DOCKER=1" .env >nul
  if not errorlevel 1 (
    call :start_postgres
    if errorlevel 1 goto failed
  )
)

if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import sys; assert sys.version_info >= (3, 11)" >nul 2>nul
  if not errorlevel 1 (
    ".venv\Scripts\python.exe" scripts\bootstrap.py
    goto prepared
  )
)
py -3 -c "import sys; assert sys.version_info >= (3, 11)" >nul 2>nul
if not errorlevel 1 (
  py -3 scripts\bootstrap.py
) else (
  python scripts\bootstrap.py
)
:prepared
if errorlevel 1 goto failed

echo.
echo =========================================
echo  DAU VET: http://127.0.0.1:8000
 echo =========================================
".venv\Scripts\python.exe" backend\run.py
if errorlevel 1 goto failed
exit /b 0

:start_postgres
where docker >nul 2>nul
if errorlevel 1 (
  echo [LOI] POSTGRES_DOCKER=1 nhung khong tim thay Docker CLI.
  echo Cai Docker Desktop, hoac dat POSTGRES_DOCKER=0 neu da co PostgreSQL.
  exit /b 1
)
docker info >nul 2>nul
if errorlevel 1 (
  echo [LOI] Docker Engine chua chay. Hay mo Docker Desktop va doi den khi Engine san sang.
  exit /b 1
)
echo [Dau Vet] Khoi dong PostgreSQL va doi den khi san sang...
docker compose up -d --wait db
if errorlevel 1 (
  echo [LOI] Khong khoi dong duoc PostgreSQL. Kiem tra Docker Desktop, cong POSTGRES_PORT trong .env va file .env.
  exit /b 1
)
exit /b 0

:failed
echo.
echo [LOI] Khong khoi dong duoc backend. Kiem tra Python 3.11+ va ket noi mang khi cai goi.
pause
exit /b 1
