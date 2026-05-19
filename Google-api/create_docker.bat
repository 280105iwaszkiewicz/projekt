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

echo STARTING OSRM SETUP...

docker run -t ^
-v "%cd%\docker\data:/data" ^
osrm/osrm-backend ^
osrm-extract -p /opt/foot.lua /data/poland-latest.osm.pbf

docker run -t ^
-v "%cd%\docker\data:/data" ^
osrm/osrm-backend ^
osrm-partition /data/poland-latest.osrm

docker run -t ^
-v "%cd%\docker\data:/data" ^
osrm/osrm-backend ^
osrm-customize /data/poland-latest.osrm

echo.
echo OSRM files prepared successfully.
echo Run start_docker.bat to start routing server on port 5000.
pause
