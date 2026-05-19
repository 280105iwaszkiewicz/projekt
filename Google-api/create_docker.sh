#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA_DIR="$SCRIPT_DIR/docker/data"
PBF_FILE="$DATA_DIR/poland-latest.osm.pbf"
OSRM_FILE="$DATA_DIR/poland-latest.osrm"

if ! command -v docker >/dev/null 2>&1; then
  echo "[ERROR] Nie znaleziono polecenia docker."
  echo "Zainstaluj Docker Desktop i uruchom go, potem sproboj ponownie."
  exit 1
fi

if ! docker info >/dev/null 2>&1; then
  echo "[ERROR] Docker jest zainstalowany, ale daemon nie odpowiada."
  echo "Uruchom Docker Desktop i poczekaj az status bedzie 'Engine running'."
  exit 1
fi

if [[ ! -f "$PBF_FILE" ]]; then
  echo "[ERROR] Brak pliku $PBF_FILE"
  echo "Pobierz poland-latest.osm.pbf i skopiuj do docker/data."
  exit 1
fi

echo "STARTING OSRM SETUP..."

docker run --rm -t \
  -v "$DATA_DIR:/data" \
  osrm/osrm-backend \
  osrm-extract -p /opt/foot.lua /data/poland-latest.osm.pbf

docker run --rm -t \
  -v "$DATA_DIR:/data" \
  osrm/osrm-backend \
  osrm-partition /data/poland-latest.osrm

docker run --rm -t \
  -v "$DATA_DIR:/data" \
  osrm/osrm-backend \
  osrm-customize /data/poland-latest.osrm

if [[ ! -f "$OSRM_FILE" ]]; then
  echo "[ERROR] Nie udalo sie przygotowac pliku $OSRM_FILE"
  exit 1
fi

echo "OSRM files prepared successfully."
echo "Run ./start_docker.sh to start routing server on port 5000."
