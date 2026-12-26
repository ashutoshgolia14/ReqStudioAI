@echo off
setlocal
cd /d "%~dp0"
where docker >nul 2>nul || (echo Docker is not installed.& pause & exit /b 1)
docker compose version >nul 2>nul || (echo Docker Compose v2 is unavailable.& pause & exit /b 1)
docker info >nul 2>nul || (echo Start Docker Desktop, then retry.& pause & exit /b 1)
if not exist .env copy .env.example .env >nul
echo Building and starting ReqStudio...
docker compose up --build -d
if errorlevel 1 (echo Startup failed. Run docker compose logs.& pause & exit /b 1)
echo Waiting for API, web UI and Keycloak...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='SilentlyContinue'; $ok=$false; for($i=0;$i -lt 100;$i++){ $a=$false;$w=$false;$k=$false;try{Invoke-WebRequest http://localhost:8000/api/v1/health/ready -TimeoutSec 3|Out-Null;$a=$true}catch{};try{Invoke-WebRequest http://localhost:8080/ -TimeoutSec 3|Out-Null;$w=$true}catch{};try{Invoke-WebRequest http://localhost:8081/realms/reqstudio/.well-known/openid-configuration -TimeoutSec 3|Out-Null;$k=$true}catch{};if($a -and $w -and $k){$ok=$true;break};Start-Sleep 3};if(-not $ok){exit 1}"
if errorlevel 1 (echo Startup timed out. Inspect docker compose ps and docker compose logs.& pause & exit /b 1)
echo ReqStudio ready: http://localhost:8080
echo Keycloak admin: http://localhost:8081
echo API docs: http://localhost:8000/docs
start "" "http://localhost:8080"
pause
