# Zmiany: dashboard, statystyki, blokada duplikatów, mini-kalendarz

## 1. Dashboard i statystyki

- Dodano prosty dashboard na stronie głównej.
- Dashboard pokazuje:
  - wydarzenia z dzisiaj,
  - najbliższe bloki nauki,
  - postęp wybranego planu,
  - ostatnio przeliczone statystyki.
- Statystyki nie liczą się automatycznie po wejściu na stronę ani po kliknięciu checkboxa.
- Użytkownik musi wybrać zakres dat i kliknąć `Przelicz statystyki`.
- Dodano filtrowanie statystyk po konkretnym planie albo po wszystkich planach.
- Statystyki pokazują teraz m.in.:
  - wykonane bloki,
  - procent realizacji czasu,
  - zaplanowane godziny,
  - wykonane godziny,
  - pozostały czas,
  - aktywne dni,
  - średnią naukę na aktywny dzień,
  - najlepszy dzień,
  - najczęstsze godziny rozpoczęcia nauki.

## 2. Blokada duplikatów przy wysyłaniu planu do Google

- Wybrany plan ma status `pushed_to_google`.
- Jeśli plan został już wysłany, przycisk wysyłki jest blokowany na froncie.
- Backend też blokuje ponowne wysłanie endpointu `POST /study-plans/{plan_id}/push`.
- Przy próbie ponownego wysłania backend zwraca błąd 409, żeby nie tworzyć duplikatów w Google Calendar.

## 3. Mini-kalendarz tygodniowy

- Dodano endpoint `GET /calendar-preview?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD`.
- Mini-kalendarz pokazuje tygodniowy widok 7 dni.
- Widok łączy:
  - wydarzenia zaimportowane z Google Calendar,
  - wygenerowane bloki nauki zapisane lokalnie.
- Można przełączać tydzień:
  - poprzedni tydzień,
  - aktualny tydzień,
  - następny tydzień.
- W mini-kalendarzu nie pokazujemy technicznych danych typu Google ID, tylko godzinę, nazwę, typ i lokalizację.

# Multi-user etap 1 — prawdziwy użytkownik Google

## Co dodano

- `APP_BASE_URL` w `.env` — callback Google jest teraz budowany z adresu aplikacji:
  - lokalnie: `http://localhost:8000/auth/google/callback`,
  - przy tunelu/VPS później wystarczy zmienić `APP_BASE_URL`.
- Rozszerzono tabelę `users` o:
  - `google_sub`,
  - `email`,
  - `last_login_at`.
- Dodano tabelę `google_credentials` z tokenami Google dla konkretnego `user_id`.
- Po logowaniu Google aplikacja pobiera profil użytkownika z Google:
  - Google ID / `sub`,
  - email,
  - nazwę użytkownika.
- Jeżeli ten sam użytkownik zaloguje się ponownie, aplikacja odnajduje go po `google_sub` albo emailu i nie tworzy nowego konta.
- Tokeny Google są zapisane w SQLite, więc nie znikają po zwykłym restarcie aplikacji.
- Dodano endpoint testowy `GET /users`, który pokazuje znanych użytkowników aplikacji.

## Jak testować lokalnie

1. Uruchom aplikację:
   ```powershell
   .\start_project.bat
   ```
2. Wejdź na:
   ```text
   http://localhost:8000/
   ```
3. Zaloguj się kontem Google A.
4. Sprawdź status — powinien pokazać email konta Google.
5. Wejdź na:
   ```text
   http://localhost:8000/users
   ```
   Powinien być widoczny użytkownik z emailem i `has_google_credentials: true`.
6. Otwórz inną przeglądarkę / profil Chrome / tryb incognito.
7. Wejdź ponownie na `http://localhost:8000/` i zaloguj się kontem Google B.
8. Ponownie sprawdź `/users` — powinny być dwa różne konta Google.
