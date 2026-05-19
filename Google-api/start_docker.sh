#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA_DIR="$SCRIPT_DIR/docker/data"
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

if [[ ! -f "$OSRM_FILE" ]]; then
  echo "[ERROR] Brak przygotowanych plikow OSRM."
  echo "Najpierw uruchom ./create_docker.sh."
  exit 1
fi

echo "STARTING OSRM SERVER on http://localhost:5000 ..."
docker run --rm -it \
  -p 5000:5000 \
  -v "$DATA_DIR:/data" \
  osrm/osrm-backend \
  osrm-routed --algorithm mld /data/poland-latest.osrm
