# Study Planner - minimum z bazą SQLite

## Co robi ta wersja
- loguje do Google Calendar,
- pobiera wydarzenia z Google,
- zapisuje je lokalnie do SQLite,
- generuje plan na podstawie danych z bazy,
- wysyła plan do Google Calendar.
- eksportuje dane do CSV (bloki / plany / statystyki),
- (opcjonalnie) uwzględnia czas dojścia/dojazdu między wydarzeniami, gdy działa OSRM i są lokalizacje.

## Baza danych
Po pierwszym uruchomieniu tworzy się plik:
- `study_planner.db`

Tabela:
- `calendar_events`
- `study_stats_snapshots` (historia przeliczonych statystyk z endpointu `/stats`)

## Jak uruchomić
1. Wejdź do folderu `Google-api`
2. Uruchom:
   - PowerShell: `./start_project.bat`
   - albo ręcznie:
     - `python -m venv .venv`
     - `./.venv/Scripts/python.exe -m pip install -r requirements.txt`
     - `./.venv/Scripts/python.exe main_google_api.py`
3. Otwórz `http://127.0.0.1:8000/`
4. Kliknij:
   - `Zaloguj Google`
   - `Importuj eventy do bazy`
   - `Pokaż eventy z bazy`
   - `Generuj plan z bazy`
   - `Wyślij plan do Google`

## Jak zrobić dockera do OSRM
1. Zainstaluj Docker Desktop i uruchom go.
2. Pobierz `poland-latest.osm.pbf` z https://download.geofabrik.de/europe/poland.html i umieść plik w `docker/data/`.
3. Uruchom przygotowanie danych OSRM:
   - Windows: `create_docker.bat`
   - macOS/Linux: `./create_docker.sh`
4. Uruchom serwer OSRM:
   - Windows: `start_docker.bat`
   - macOS/Linux: `./start_docker.sh`
5. Test:
   - `http://localhost:5000/route/v1/foot/17.061,51.108;17.0385,51.1079?overview=false`

Jeśli pojawia się błąd `docker: command not found`, Docker Desktop nie jest zainstalowany albo nie jest dostępny w PATH.
Jeśli pojawia się błąd o daemonie, uruchom Docker Desktop i poczekaj aż engine wystartuje.

## Eksport CSV
Endpoint:
- `GET /export/csv?kind=blocks&start_date=YYYY-MM-DD&end_date=YYYY-MM-DD&plan_id=...`
- `GET /export/csv?kind=plans`
- `GET /export/csv?kind=stats&start_date=YYYY-MM-DD&end_date=YYYY-MM-DD&plan_id=...`

## OSRM (dynamiczny bufor lokalizacji)
Domyślnie aplikacja próbuje policzyć czas przejścia/dojazdu między kolejnymi wydarzeniami w kalendarzu
przez OSRM (`http://localhost:5000`). Miejsce nauki użytkownik wpisuje w panelu preferencji na stronie.
Jeśli OSRM nie działa albo nie da się zgeokodować lokalizacji, stosowany jest fallback 15 minut.

Zmienne środowiskowe:
- `OSRM_BASE_URL` (default: `http://localhost:5000`)
- `OSRM_FALLBACK_BASE_URL` (default: `https://router.project-osrm.org`)
- `OSRM_PROFILE` (default: `foot`)
