from datetime import datetime, timedelta
import os
import math
from zoneinfo import ZoneInfo

import requests

from Google_calendar_api import add_event, delete_google_event, google_event_exists
from db import (
    calendar_event_exists,
    clear_study_block_google_event_id,
    delete_calendar_event_by_google_id,
    get_calendar_events,
    get_study_block,
    get_study_blocks_by_plan,
    get_study_plan,
    get_user_preferences,
    insert_calendar_event,
    refresh_study_plan_google_status,
    update_study_block_google_event_id,
)

TIMEZONE = ZoneInfo("Europe/Warsaw")


def parse_datetime(value: str):
    if not value:
        raise ValueError("Pusty czas wydarzenia.")

    value = value.strip()

    if "T" in value:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=TIMEZONE)
        return dt.astimezone(TIMEZONE)

    return datetime.fromisoformat(value).replace(tzinfo=TIMEZONE)


def get_busy_slots_from_saved_events(events):
    busy_slots = []

    for event in events:
        start_data = event.get("start_time")
        end_data = event.get("end_time")

        if start_data and end_data:
            start_dt = parse_datetime(start_data)
            end_dt = parse_datetime(end_data)
            busy_slots.append((start_dt, end_dt))

    return busy_slots


def overlaps(start1, end1, start2, end2):
    return start1 < end2 and start2 < end1


def is_free(candidate_start, candidate_end, busy_slots):
    for busy_start, busy_end in busy_slots:
        if overlaps(candidate_start, candidate_end, busy_start, busy_end):
            return False
    return True


def generate_study_plan_from_saved_events(user_id: int, total_hours, deadline_str):
    preferences = get_user_preferences(user_id)

    preferred_start_hour = int(preferences["preferred_start_hour"])
    preferred_end_hour = int(preferences["preferred_end_hour"])
    block_minutes = int(preferences["block_minutes"])
    break_minutes = int(preferences["break_minutes"])
    max_daily_study_minutes = int(preferences["max_daily_study_minutes"])

    if int(total_hours) <= 0:
        raise ValueError("Liczba godzin nauki musi być większa od zera.")

    if not deadline_str:
        raise ValueError("Brak deadline.")

    now = datetime.now(TIMEZONE)
    deadline = datetime.strptime(deadline_str, "%Y-%m-%d %H:%M").replace(tzinfo=TIMEZONE)

    if deadline <= now:
        raise ValueError("Deadline musi być w przyszłości.")

    if preferred_start_hour >= preferred_end_hour:
        raise ValueError("Godzina początku musi być mniejsza niż godzina końca.")

    saved_events = get_calendar_events(user_id)
    busy_slots = get_busy_slots_from_saved_events(saved_events)

    study_blocks = []
    remaining_minutes = int(total_hours) * 60
    current_day = now.replace(hour=0, minute=0, second=0, microsecond=0)

    while current_day <= deadline and remaining_minutes > 0:
        day_start = current_day.replace(hour=preferred_start_hour, minute=0)
        day_end = current_day.replace(hour=preferred_end_hour, minute=0)

        if current_day.date() == now.date() and day_start < now:
            day_start = now + timedelta(minutes=5)

        daily_planned = 0
        current_time = day_start

        while (
            current_time < day_end
            and remaining_minutes > 0
            and daily_planned < max_daily_study_minutes
        ):
            current_block_minutes = min(
                block_minutes,
                remaining_minutes,
                max_daily_study_minutes - daily_planned,
            )

            candidate_start = current_time
            candidate_end = candidate_start + timedelta(minutes=current_block_minutes)

            if candidate_end > day_end:
                break

            if candidate_end > deadline:
                break

            if is_free(candidate_start, candidate_end, busy_slots):
                study_blocks.append((candidate_start, candidate_end))
                remaining_minutes -= current_block_minutes
                daily_planned += current_block_minutes
                current_time = candidate_end + timedelta(minutes=break_minutes)
            else:
                current_time += timedelta(minutes=15)

        current_day += timedelta(days=1)

    return study_blocks


def save_blocks_to_google(user_id: int, blocks: list[dict]):
    pushed = []
    skipped = []

    for block in blocks:
        block_id = int(block["id"])
        fresh_block = get_study_block(user_id, block_id)

        if not fresh_block:
            continue

        title = fresh_block["title"]
        start_iso = fresh_block["start_time"]
        end_iso = fresh_block["end_time"]

        if fresh_block.get("google_event_id"):
            skipped.append(
                {
                    "title": title,
                    "start_time": start_iso,
                    "end_time": end_iso,
                    "reason": "Blok był już wysłany do Google.",
                }
            )
            continue

        if calendar_event_exists(user_id, title, start_iso, end_iso):
            skipped.append(
                {
                    "title": title,
                    "start_time": start_iso,
                    "end_time": end_iso,
                    "reason": "Wydarzenie istnieje już w bazie.",
                }
            )
            continue

        new_event = add_event(
            user_id,
            start_iso,
            end_iso,
            title,
            "Wroclaw",
        )

        insert_calendar_event(user_id, new_event, source="study_block")
        update_study_block_google_event_id(user_id, block_id, new_event.get("id"))
        pushed.append(new_event)

    return {
        "pushed": pushed,
        "skipped": skipped,
    }

def sync_plan_google_state(user_id: int, plan_id: int):
    plan = get_study_plan(user_id, plan_id)
    if not plan:
        raise ValueError("Nie znaleziono planu nauki.")

    blocks = get_study_blocks_by_plan(user_id, plan_id)
    checked_count = 0
    missing_count = 0
    still_exists_count = 0

    for block in blocks:
        event_id = block.get("google_event_id")
        if not event_id:
            continue

        checked_count += 1

        if google_event_exists(user_id, event_id):
            still_exists_count += 1
            continue

        missing_count += 1
        clear_study_block_google_event_id(user_id, int(block["id"]))
        delete_calendar_event_by_google_id(user_id, event_id)

    refreshed_plan = refresh_study_plan_google_status(user_id, plan_id)

    return {
        "message": "Status Google Calendar został zsynchronizowany.",
        "checked_count": checked_count,
        "missing_count": missing_count,
        "still_exists_count": still_exists_count,
        "plan": refreshed_plan,
        "blocks": get_study_blocks_by_plan(user_id, plan_id),
    }


def delete_plan_from_google(user_id: int, plan_id: int):
    plan = get_study_plan(user_id, plan_id)
    if not plan:
        raise ValueError("Nie znaleziono planu nauki.")

    blocks = get_study_blocks_by_plan(user_id, plan_id)
    deleted_count = 0
    already_missing_count = 0
    skipped_count = 0

    for block in blocks:
        event_id = block.get("google_event_id")
        if not event_id:
            skipped_count += 1
            continue

        deleted = delete_google_event(user_id, event_id)
        if deleted:
            deleted_count += 1
        else:
            already_missing_count += 1

        clear_study_block_google_event_id(user_id, int(block["id"]))
        delete_calendar_event_by_google_id(user_id, event_id)

    refreshed_plan = refresh_study_plan_google_status(user_id, plan_id)

    return {
        "message": "Plan został usunięty z Google Calendar. Lokalny plan został zachowany.",
        "deleted_count": deleted_count,
        "already_missing_count": already_missing_count,
        "skipped_count": skipped_count,
        "plan": refreshed_plan,
        "blocks": get_study_blocks_by_plan(user_id, plan_id),
    }



# --- MULTI USER GROUP PLANS PATCH ---

def get_busy_slots_from_saved_blocks(blocks):
    busy_slots = []

    for block in blocks:
        start_data = block.get("start_time")
        end_data = block.get("end_time")

        if start_data and end_data:
            start_dt = parse_datetime(start_data)
            end_dt = parse_datetime(end_data)
            busy_slots.append((start_dt, end_dt))

    return busy_slots


def generate_study_plan_for_users(owner_user_id: int, participant_user_ids: list[int], total_hours, deadline_str):
    from db import get_calendar_events_for_users, get_study_blocks, normalize_participant_user_ids

    participant_ids = normalize_participant_user_ids(owner_user_id, participant_user_ids)
    preferences = get_user_preferences(owner_user_id)

    preferred_start_hour = int(preferences["preferred_start_hour"])
    preferred_end_hour = int(preferences["preferred_end_hour"])
    block_minutes = int(preferences["block_minutes"])
    break_minutes = int(preferences["break_minutes"])
    max_daily_study_minutes = int(preferences["max_daily_study_minutes"])

    if int(total_hours) <= 0:
        raise ValueError("Liczba godzin nauki musi być większa od zera.")

    if not deadline_str:
        raise ValueError("Brak deadline.")

    now = datetime.now(TIMEZONE)
    deadline = datetime.strptime(deadline_str, "%Y-%m-%d %H:%M").replace(tzinfo=TIMEZONE)

    if deadline <= now:
        raise ValueError("Deadline musi być w przyszłości.")

    if preferred_start_hour >= preferred_end_hour:
        raise ValueError("Godzina początku musi być mniejsza niż godzina końca.")

    saved_events = get_calendar_events_for_users(participant_ids)
    busy_slots = get_busy_slots_from_saved_events(saved_events)

    # Istniejące bloki nauki uczestników traktujemy jako zajęty czas,
    # żeby nowy wspólny plan nie wjeżdżał na już zaplanowaną naukę.
    for participant_id in participant_ids:
        existing_blocks = get_study_blocks(participant_id)
        busy_slots.extend(get_busy_slots_from_saved_blocks(existing_blocks))

    study_blocks = []
    remaining_minutes = int(total_hours) * 60
    current_day = now.replace(hour=0, minute=0, second=0, microsecond=0)

    while current_day <= deadline and remaining_minutes > 0:
        day_start = current_day.replace(hour=preferred_start_hour, minute=0)
        day_end = current_day.replace(hour=preferred_end_hour, minute=0)

        if current_day.date() == now.date() and day_start < now:
            day_start = now + timedelta(minutes=5)

        daily_planned = 0
        current_time = day_start

        while (
            current_time < day_end
            and remaining_minutes > 0
            and daily_planned < max_daily_study_minutes
        ):
            current_block_minutes = min(
                block_minutes,
                remaining_minutes,
                max_daily_study_minutes - daily_planned,
            )

            candidate_start = current_time
            candidate_end = candidate_start + timedelta(minutes=current_block_minutes)

            if candidate_end > day_end:
                break

            if candidate_end > deadline:
                break

            if is_free(candidate_start, candidate_end, busy_slots):
                study_blocks.append((candidate_start, candidate_end))
                busy_slots.append((candidate_start, candidate_end))
                remaining_minutes -= current_block_minutes
                daily_planned += current_block_minutes
                current_time = candidate_end + timedelta(minutes=break_minutes)
            else:
                current_time += timedelta(minutes=15)

        current_day += timedelta(days=1)

    if remaining_minutes > 0:
        planned_hours = (int(total_hours) * 60 - remaining_minutes) / 60
        raise ValueError(
            f"Nie udało się zaplanować całego czasu dla wszystkich uczestników. Zaplanowano {planned_hours:.2f}h z {int(total_hours)}h. Spróbuj wydłużyć deadline albo zakres godzin nauki."
        )

    return study_blocks


def generate_study_plan_from_saved_events(user_id: int, total_hours, deadline_str):
    return generate_study_plan_for_users(user_id, [user_id], total_hours, deadline_str)


# --- GROUP PUSH / LOCALIZATION BUFFER PATCH ---
# Bufor między wydarzeniami jest liczony dynamicznie, gdy mamy lokalizacje i działa OSRM.
# W innym wypadku stosujemy stały fallback.
DEFAULT_LOCATION_TRANSITION_BREAK_MINUTES = 15


OSRM_BASE_URL = os.getenv("OSRM_BASE_URL", "http://localhost:5000").rstrip("/")
OSRM_FALLBACK_BASE_URL = os.getenv("OSRM_FALLBACK_BASE_URL", "https://router.project-osrm.org").rstrip("/")
OSRM_PROFILE = os.getenv("OSRM_PROFILE", "foot")
OSRM_TIMEOUT_SECONDS = float(os.getenv("OSRM_TIMEOUT_SECONDS", "0.8"))
GEOCODE_TIMEOUT_SECONDS = float(os.getenv("GEOCODE_TIMEOUT_SECONDS", "1.2"))

# Prosty cache w pamięci procesu – wystarczy na potrzeby generowania planu.
_GEOCODE_CACHE: dict[str, tuple[float, float] | None] = {}
_OSRM_CACHE: dict[tuple[tuple[float, float], tuple[float, float], str], int | None] = {}


def _parse_lonlat(location: str) -> tuple[float, float] | None:
    """
    Akceptujemy:
    - "lat,lon" albo "lon,lat" (rozpoznajemy po zakresie wartości)
    - z dodatkowymi spacjami
    """
    if not location:
        return None
    raw = location.strip()
    if "," not in raw:
        return None
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    if len(parts) != 2:
        return None
    try:
        a = float(parts[0])
        b = float(parts[1])
    except ValueError:
        return None

    # Heurystyka: latitude jest w [-90, 90], longitude w [-180, 180]
    if -90 <= a <= 90 and -180 <= b <= 180:
        # najczęstszy zapis: lat,lon
        return (b, a)  # lon, lat
    if -180 <= a <= 180 and -90 <= b <= 90:
        return (a, b)  # lon, lat
    return None


def _geocode_location_to_lonlat(location: str) -> tuple[float, float] | None:
    key = (location or "").strip()
    if not key:
        return None

    if key in _GEOCODE_CACHE:
        return _GEOCODE_CACHE[key]

    # 1) spróbuj, czy to nie są już współrzędne
    parsed = _parse_lonlat(key)
    if parsed is not None:
        _GEOCODE_CACHE[key] = parsed
        return parsed

    # 2) best-effort Nominatim (bez geopy)
    try:
        resp = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={
                "q": key,
                "format": "jsonv2",
                "limit": 1,
            },
            headers={
                # Nominatim wymaga sensownego UA; trzymamy krótko i jasno.
                "User-Agent": "study-planner/1.0 (team project)",
            },
            timeout=GEOCODE_TIMEOUT_SECONDS,
        )
        resp.raise_for_status()
        data = resp.json() or []
        if not data:
            _GEOCODE_CACHE[key] = None
            return None

        lat = float(data[0]["lat"])
        lon = float(data[0]["lon"])
        _GEOCODE_CACHE[key] = (lon, lat)
        return (lon, lat)
    except Exception:
        _GEOCODE_CACHE[key] = None
        return None


def _osrm_travel_minutes(from_lonlat: tuple[float, float], to_lonlat: tuple[float, float]) -> int | None:
    cache_key = (from_lonlat, to_lonlat, OSRM_PROFILE)
    if cache_key in _OSRM_CACHE:
        return _OSRM_CACHE[cache_key]

    (lon1, lat1) = from_lonlat
    (lon2, lat2) = to_lonlat

    providers: list[str] = [OSRM_BASE_URL]
    if OSRM_FALLBACK_BASE_URL and OSRM_FALLBACK_BASE_URL not in providers:
        providers.append(OSRM_FALLBACK_BASE_URL)

    for base_url in providers:
        url = f"{base_url}/route/v1/{OSRM_PROFILE}/{lon1},{lat1};{lon2},{lat2}"
        try:
            resp = requests.get(
                url,
                params={"overview": "false"},
                timeout=OSRM_TIMEOUT_SECONDS,
            )
            resp.raise_for_status()
            payload = resp.json() or {}
            routes = payload.get("routes") or []
            if not routes:
                continue

            seconds = float(routes[0].get("duration") or 0)
            minutes = int(math.ceil(seconds / 60.0))
            _OSRM_CACHE[cache_key] = minutes
            return minutes
        except Exception:
            continue

    _OSRM_CACHE[cache_key] = None
    return None


def _clamp_minutes(value: int, min_value: int = 0, max_value: int = 120) -> int:
    return max(min_value, min(max_value, int(value)))


def get_location_transition_break_minutes(
    from_location: str | None,
    to_location: str | None,
    default_minutes: int = DEFAULT_LOCATION_TRANSITION_BREAK_MINUTES,
) -> int:
    """
    Zwraca czas przejścia/dojazdu w minutach między dwoma lokalizacjami.
    Jeżeli nie da się policzyć (brak lokalizacji, brak geokodowania, brak OSRM),
    zwraca fallback.
    """
    if not from_location or not to_location:
        return int(default_minutes)

    from_ll = _geocode_location_to_lonlat(from_location)
    to_ll = _geocode_location_to_lonlat(to_location)
    if not from_ll or not to_ll:
        return int(default_minutes)

    minutes = _osrm_travel_minutes(from_ll, to_ll)
    if minutes is None:
        return int(default_minutes)

    # Nie schodzimy poniżej fallbacku, bo zwykle dochodzi jeszcze czas na wyjście/wejście.
    return _clamp_minutes(max(int(default_minutes), minutes))


def get_busy_slots_from_saved_events(
    events,
    add_location_buffer: bool = True,
    participant_user_ids: list[int] | None = None,
    study_locations_by_user: dict[int, str] | None = None,
):
    busy_slots = []
    study_locations_by_user = study_locations_by_user or {}

    # Grupujemy po user_id, bo każdy uczestnik może mieć inne miejsce nauki.
    grouped: dict[int, list[dict]] = {}
    for event in events or []:
        uid = int(event.get("user_id") or 0)
        grouped.setdefault(uid, []).append(event)

    for user_id, user_events in grouped.items():
        study_location = study_locations_by_user.get(int(user_id), "")

        # Sortowanie po starcie daje stabilny wynik i ułatwia debugowanie listy zajętości.
        def _start_key(e: dict):
            raw = e.get("start_time") or ""
            try:
                return parse_datetime(raw)
            except Exception:
                return raw

        ordered = sorted(user_events, key=_start_key)

        for idx, event in enumerate(ordered):
            start_data = event.get("start_time")
            end_data = event.get("end_time")
            if not start_data or not end_data:
                continue

            start_dt = parse_datetime(start_data)
            end_dt = parse_datetime(end_data)

            if add_location_buffer:
                cur_loc = event.get("location") or ""
                buffer_before = get_location_transition_break_minutes(study_location, cur_loc)
                buffer_after = get_location_transition_break_minutes(cur_loc, study_location)

                start_dt = start_dt - timedelta(minutes=buffer_before)
                end_dt = end_dt + timedelta(minutes=buffer_after)

            busy_slots.append((start_dt, end_dt))

    return busy_slots


def save_blocks_to_google(user_id: int, blocks: list[dict]):
    from db import (
        calendar_event_exists,
        clear_study_block_google_event_for_user,
        delete_calendar_event_by_google_id,
        get_google_credentials,
        get_plan_participants,
        get_study_block,
        get_study_block_google_event,
        insert_calendar_event,
        refresh_study_plan_google_status,
        upsert_study_block_google_event,
        update_study_block_google_event_id,
    )

    pushed = []
    skipped = []

    if not blocks:
        return {"pushed": pushed, "skipped": skipped}

    plan_id = int(blocks[0]["plan_id"])
    participants = get_plan_participants(plan_id)
    if not participants:
        participants = [{"id": int(user_id), "display_name": "Aktualny użytkownik", "email": None}]

    for block in blocks:
        block_id = int(block["id"])
        fresh_block = get_study_block(user_id, block_id)

        if not fresh_block:
            continue

        title = fresh_block["title"]
        start_iso = fresh_block["start_time"]
        end_iso = fresh_block["end_time"]

        for participant in participants:
            participant_id = int(participant["id"])
            participant_label = participant.get("email") or participant.get("display_name") or f"user {participant_id}"

            credentials = get_google_credentials(participant_id)
            if not credentials:
                skipped.append(
                    {
                        "title": title,
                        "start_time": start_iso,
                        "end_time": end_iso,
                        "user_id": participant_id,
                        "user_label": participant_label,
                        "reason": "Uczestnik nie ma aktywnego logowania Google.",
                    }
                )
                continue

            existing_link = get_study_block_google_event(block_id, participant_id)
            if existing_link and existing_link.get("google_event_id"):
                existing_event_id = existing_link["google_event_id"]
                if google_event_exists(participant_id, existing_event_id):
                    skipped.append(
                        {
                            "title": title,
                            "start_time": start_iso,
                            "end_time": end_iso,
                            "user_id": participant_id,
                            "user_label": participant_label,
                            "reason": "Ten blok był już wysłany do kalendarza tego uczestnika.",
                        }
                    )
                    continue

                clear_study_block_google_event_for_user(block_id, participant_id)
                delete_calendar_event_by_google_id(participant_id, existing_event_id)

            if calendar_event_exists(participant_id, title, start_iso, end_iso):
                skipped.append(
                    {
                        "title": title,
                        "start_time": start_iso,
                        "end_time": end_iso,
                        "user_id": participant_id,
                        "user_label": participant_label,
                        "reason": "Podobne wydarzenie istnieje już w bazie tego uczestnika.",
                    }
                )
                continue

            participant_preferences = get_user_preferences(participant_id)
            study_location = (participant_preferences.get("study_location") or "Wroclaw").strip() or "Wroclaw"

            new_event = add_event(
                participant_id,
                start_iso,
                end_iso,
                title,
                study_location,
            )

            insert_calendar_event(participant_id, new_event, source="study_block")
            upsert_study_block_google_event(block_id, participant_id, new_event.get("id"))

            # Pole w study_blocks zostaje jako kompatybilność dla starych planów solo.
            if participant_id == int(fresh_block["user_id"]):
                update_study_block_google_event_id(user_id, block_id, new_event.get("id"))

            pushed.append(
                {
                    "event": new_event,
                    "user_id": participant_id,
                    "user_label": participant_label,
                    "block_id": block_id,
                }
            )

    refresh_study_plan_google_status(user_id, plan_id)
    return {"pushed": pushed, "skipped": skipped}


def sync_plan_google_state(user_id: int, plan_id: int):
    from db import (
        clear_study_block_google_event_for_user,
        delete_calendar_event_by_google_id,
        get_study_block_google_events_by_plan,
        get_study_blocks_by_plan,
        get_study_plan,
        refresh_study_plan_google_status,
    )

    plan = get_study_plan(user_id, plan_id)
    if not plan:
        raise ValueError("Nie znaleziono planu nauki.")

    links = get_study_block_google_events_by_plan(plan_id)
    checked_count = 0
    missing_count = 0
    still_exists_count = 0

    for link in links:
        event_id = link.get("google_event_id")
        if not event_id:
            continue

        checked_count += 1
        participant_id = int(link["user_id"])
        block_id = int(link["block_id"])

        if google_event_exists(participant_id, event_id):
            still_exists_count += 1
            continue

        missing_count += 1
        clear_study_block_google_event_for_user(block_id, participant_id)
        delete_calendar_event_by_google_id(participant_id, event_id)

    refreshed_plan = refresh_study_plan_google_status(user_id, plan_id)

    return {
        "message": "Status Google Calendar został zsynchronizowany.",
        "checked_count": checked_count,
        "missing_count": missing_count,
        "still_exists_count": still_exists_count,
        "plan": refreshed_plan,
        "blocks": get_study_blocks_by_plan(user_id, plan_id),
    }


def delete_plan_from_google(user_id: int, plan_id: int):
    from db import (
        clear_study_block_google_event_for_user,
        delete_calendar_event_by_google_id,
        get_study_block_google_events_by_plan,
        get_study_blocks_by_plan,
        get_study_plan,
        refresh_study_plan_google_status,
    )

    plan = get_study_plan(user_id, plan_id)
    if not plan:
        raise ValueError("Nie znaleziono planu nauki.")

    links = get_study_block_google_events_by_plan(plan_id)
    deleted_count = 0
    already_missing_count = 0
    skipped_count = 0

    for link in links:
        event_id = link.get("google_event_id")
        if not event_id:
            skipped_count += 1
            continue

        participant_id = int(link["user_id"])
        block_id = int(link["block_id"])

        deleted = delete_google_event(participant_id, event_id)
        if deleted:
            deleted_count += 1
        else:
            already_missing_count += 1

        clear_study_block_google_event_for_user(block_id, participant_id)
        delete_calendar_event_by_google_id(participant_id, event_id)

    refreshed_plan = refresh_study_plan_google_status(user_id, plan_id)

    return {
        "message": "Plan został usunięty z Google Calendar. Lokalny plan został zachowany.",
        "deleted_count": deleted_count,
        "already_missing_count": already_missing_count,
        "skipped_count": skipped_count,
        "plan": refreshed_plan,
        "blocks": get_study_blocks_by_plan(user_id, plan_id),
    }


def generate_study_plan_for_users(owner_user_id: int, participant_user_ids: list[int], total_hours, deadline_str):
    from db import get_calendar_events_for_users, get_study_blocks, normalize_participant_user_ids

    participant_ids = normalize_participant_user_ids(owner_user_id, participant_user_ids)
    preferences = get_user_preferences(owner_user_id)
    participant_preferences = {
        participant_id: get_user_preferences(participant_id)
        for participant_id in participant_ids
    }
    study_locations_by_user = {
        participant_id: (prefs.get("study_location") or "").strip()
        for participant_id, prefs in participant_preferences.items()
    }

    preferred_start_hour = int(preferences["preferred_start_hour"])
    preferred_end_hour = int(preferences["preferred_end_hour"])
    block_minutes = int(preferences["block_minutes"])
    break_minutes = int(preferences["break_minutes"])
    max_daily_study_minutes = int(preferences["max_daily_study_minutes"])

    if int(total_hours) <= 0:
        raise ValueError("Liczba godzin nauki musi być większa od zera.")

    if not deadline_str:
        raise ValueError("Brak deadline.")

    now = datetime.now(TIMEZONE)
    deadline = datetime.strptime(deadline_str, "%Y-%m-%d %H:%M").replace(tzinfo=TIMEZONE)

    if deadline <= now:
        raise ValueError("Deadline musi być w przyszłości.")

    if preferred_start_hour >= preferred_end_hour:
        raise ValueError("Godzina początku musi być mniejsza niż godzina końca.")

    saved_events = get_calendar_events_for_users(participant_ids)
    busy_slots = get_busy_slots_from_saved_events(
        saved_events,
        add_location_buffer=True,
        participant_user_ids=participant_ids,
        study_locations_by_user=study_locations_by_user,
    )

    for participant_id in participant_ids:
        existing_blocks = get_study_blocks(participant_id)
        busy_slots.extend(get_busy_slots_from_saved_blocks(existing_blocks))

    study_blocks = []
    remaining_minutes = int(total_hours) * 60
    current_day = now.replace(hour=0, minute=0, second=0, microsecond=0)

    while current_day <= deadline and remaining_minutes > 0:
        day_start = current_day.replace(hour=preferred_start_hour, minute=0)
        day_end = current_day.replace(hour=preferred_end_hour, minute=0)

        if current_day.date() == now.date() and day_start < now:
            day_start = now + timedelta(minutes=5)

        daily_planned = 0
        current_time = day_start

        while (
            current_time < day_end
            and remaining_minutes > 0
            and daily_planned < max_daily_study_minutes
        ):
            current_block_minutes = min(
                block_minutes,
                remaining_minutes,
                max_daily_study_minutes - daily_planned,
            )

            candidate_start = current_time
            candidate_end = candidate_start + timedelta(minutes=current_block_minutes)

            if candidate_end > day_end:
                break

            if candidate_end > deadline:
                break

            if is_free(candidate_start, candidate_end, busy_slots):
                study_blocks.append((candidate_start, candidate_end))
                busy_slots.append((candidate_start, candidate_end))
                remaining_minutes -= current_block_minutes
                daily_planned += current_block_minutes
                current_time = candidate_end + timedelta(minutes=break_minutes)
            else:
                current_time += timedelta(minutes=15)

        current_day += timedelta(days=1)

    if remaining_minutes > 0:
        planned_hours = (int(total_hours) * 60 - remaining_minutes) / 60
        raise ValueError(
            f"Nie udało się zaplanować całego czasu dla wszystkich uczestników. Zaplanowano {planned_hours:.2f}h z {int(total_hours)}h. Spróbuj wydłużyć deadline albo zakres godzin nauki."
        )

    return study_blocks


def generate_study_plan_from_saved_events(user_id: int, total_hours, deadline_str):
    return generate_study_plan_for_users(user_id, [user_id], total_hours, deadline_str)
