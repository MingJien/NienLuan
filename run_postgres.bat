@echo off
setlocal
cd /d "%~dp0"

if not exist ".env" (
  echo [LOI] Chua co file .env.
  echo Sao chep .env.example thanh .env, dat mat khau, roi chay lai.
  exit /b 1
)

where docker >nul 2>nul
if errorlevel 1 (
  echo [LOI] Khong tim thay Docker CLI. Cai Docker Desktop truoc.
  exit /b 1
)
docker info >nul 2>nul
if errorlevel 1 (
  echo [LOI] Docker Engine chua chay. Hay mo Docker Desktop va doi den khi Engine san sang.
  exit /b 1
)

docker compose up -d --wait db
if errorlevel 1 (
  echo [LOI] Khong khoi dong duoc PostgreSQL. Kiem tra cong POSTGRES_PORT trong .env va file .env.
  exit /b 1
)
echo PostgreSQL san sang tai 127.0.0.1:5432.
