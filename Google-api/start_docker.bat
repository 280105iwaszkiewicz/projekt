@echo off
setlocal

where docker >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Nie znaleziono polecenia docker.
  echo Zainstaluj Docker Desktop i uruchom go, potem sprobuj ponownie.
  exit /b 1
)

docker info >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Docker jest zainstalowany, ale daemon nie odpowiada.
  echo Uruchom Docker Desktop i poczekaj az status bedzie "Engine running".
  exit /b 1
)

if not exist "%cd%\docker\data\poland-latest.osrm" (
  echo [ERROR] Brak przygotowanych plikow OSRM.
  echo Najpierw uruchom create_docker.bat.
  exit /b 1
)

echo STARTING OSRM SERVER...

docker run -t -i ^
-p 5000:5000 ^
-v "%cd%\docker\data:/data" ^
osrm/osrm-backend ^
osrm-routed --algorithm mld /data/poland-latest.osrm

pause
