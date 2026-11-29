# v50 — ograniczona recenzja wariantu GitHub Actions

Data: 2026-11-29. Recenzent: `/root/access_evidence`.

**Wynik: w odczytanej wersji nie znalazłem błędu blokującego w zakresie utrwalenia rezerwacji przed HTTP, przywracania stanu, ochrony przed konfliktem Git ani zapobiegania pętli własnych uruchomień. Jedna drobna korekta opisu jest wskazana. To ocena statyczna, nie potwierdzenie wdrożenia lub wykonania w GitHub.**

## Zakres

Po jednorazowym powiadomieniu wykonawcy o gotowości odczytano pliki w `/private/tmp/evar_v50_github/`: `.github/workflows/evar-metadata.yml`, `actions/run_cycle.py`, `actions/execute_cycle.py`, `actions/state_git.py`, `README_PL.md` i `PLAN_PL.md`. Uzupełniająco odczytano `.gitignore` oraz fragmenty `cloud_worker.py` i `monitor.py` potrzebne do ustalenia kolejności inicjalizacji i rezerwacji. Fragmenty pominięte przez limit wyjścia narzędzia odczytano osobno; nie była to ponowna recenzja zmienionej implementacji.

Nie wykonywano połączeń sieciowych, treningu, testów, symulacji, poleceń Git ani edycji recenzowanych plików. Nie audytowano helpera PubMed, całego publicznego pakietu, wszystkich danych ani wersji zależności. Weryfikacja helpera i przypiętych SHA należy do koordynatora. Zapowiedziane lokalne testy wykonawcy nie stanowią testów wykonanych przez tego recenzenta.

## Ustalenia

1. **Trwała rezerwacja poprzedza HTTP.** Monitor zapisuje `attempt_reserved`, nowy dopuszczalny termin i plan przed wywołaniem przekazanego `fetch` (`monitor.py:87–95`). Wrapper `checkpointed_fetch` wykonuje checkpoint przed `fetch(payload)` (`execute_cycle.py:15–20`). Checkpoint kopiuje dozwolony stan, zapisuje receipt i wywołuje `persist(repo, context)`; dopiero jego poprawny powrót dopuszcza HTTP (`execute_cycle.py:33–42`). `persist` wymaga poprawnego zwykłego push, a następnie aktualizuje bazowy commit kontekstu (`state_git.py:80–96`). Wyjątek nie przechodzi do wywołania HTTP. Dotyczy to zarówno esearch, jak i esummary.

2. **Restart nie resetuje istniejącej rezerwacji do seeda.** Przygotowanie pobiera aktualny main i przywraca wyłącznie dozwolony stan. Odtwarzanie kopiuje go do katalogu roboczego przed uruchomieniem dziecka. `prepare_layout` używa seeda tylko przy nieobecnym pliku monitora, a `copy_once` nie nadpisuje istniejącego pliku (`cloud_worker.py:38–58, 83–100`). Ponownie odczytane `attempt_reserved` jest oznaczane jako przerwana próba z zachowaniem terminu (`monitor.py:74–78`). Ochrona nie obejmuje ręcznego cofnięcia/usunięcia zdalnego stanu, co README jawnie przyznaje.

3. **Zwykły błąd i twarde przerwanie mają rozdzielone gwarancje.** Zwykły błąd lub timeout dziecka prowadzi do końcowej kopii i receipts w `finally`; workflow ma dodatkowy krok persist z `always()` po udanym prepare. Nie gwarantuje to zachowania końcowej odpowiedzi po SIGKILL, utracie runnera lub konflikcie. W takim przypadku wcześniejszy checkpoint już chroni termin wysłanego żądania. README nie przedstawia utraty odpowiedzi jako udanej kontroli.

4. **Git odmawia nadpisania równoległych zmian.** Prepare weryfikuje czystość checkoutu, pochodzenie źródłowego commita i brak nowych zmian poza stanem. Persist sprawdza dozwolone ścieżki oraz zgodność bieżącego main z kontekstem. Nie używa force push; późniejszy wyścig pozostaje chroniony zwykłym push. Niepowodzenie utrwalenia jest sygnalizowane oddzielnie od przygotowanego podsumowania. Tymczasowe linki state/incoming są ignorowane przez Git i usuwane po cyklu.

5. **Brak pętli commit → uruchomienie.** Filtr push obejmuje workflow, kod, helper i seed, lecz nie `.evar-state`. Harmonogram wykonuje pojedynczy cykl; nie uruchamia stałego serwera ani treningu. Jedna grupa concurrency i `cancel-in-progress: false` ograniczają równoczesne wykonania. Nie ma pętli tworzenia pustych commitów lub mechanizmu utrzymywania harmonogramu wbrew ograniczeniom GitHub.

6. **Koszty i publikacja sekretów — zakres odczytu.** Workflow wskazuje standardowy `ubuntu-latest`, publiczne repozytorium zatwierdzone przez użytkownika, limit dziesięciu minut oraz brak cache, upload-artifact, Render i większego runnera. Nie wymaga własnych sekretów ani płatnego API. Token checkoutu pozostaje mechanizmem Git; publikacja stanu używa ograniczenia ścieżek, nie kopiuje `.git`, środowiska, locków ani wag. Komunikaty błędów Git nie wypisują przechwyconego wyjścia, a pola diagnostyczne stanu są redukowane przed zapisem publicznym. Nie jest to pełny audyt sekretów całego eksportu ani niezależna kontrola bieżącego cennika lub konfiguracji konta. Bibliograficzne pola nie mogą służyć do wprowadzania danych prywatnych.

7. **Stan nie jest przedstawiany jako live 24/7.** Publiczne podsumowanie i `STATUS_PL.md` pokazują datę zapisu i kod zakończenia. Tekst rozróżnia wynik cyklu od udanego push oraz ostrzega o opóźnionych/pominiętych harmonogramach. Nie deklaruje działania publicznego serwera, synchronizacji panelu Mac ani medycznego potwierdzenia hipotez.

## Wskazana korekta dokumentacyjna

Docstring `actions/run_cycle.py:4–5` mówi, że Git i zdalne zapisy są obsługiwane oddzielnie przez workflow, nie przez ten skrypt. Uruchamiany przez niego proces `execute_cycle.py` wykonuje jednak trwały checkpoint z commit/push **wewnątrz cyklu, przed HTTP**. Należy opisać ten wyjątek wprost, np. „The child cycle performs the required pre-HTTP Git checkpoint; the workflow also performs final persistence.” README i uzupełnienie PLAN opisują właściwą kolejność, więc jest to niespójność opisu, nie znaleziony błąd kolejności wykonania.

## Granica oceny

Przyjęcie statyczne jest warunkowe względem poprawnego uruchomienia wskazanego workflow, uprawnień repozytorium i utrzymania publicznego, standardowego wariantu. Nie poświadcza wykonania Actions, powodzenia push, zerowego rachunku w dowolnej konfiguracji ani odporności na wszystkie awarie. Kontrolę rzeczywistego pierwszego uruchomienia, zdalnego checkpointu i końcowego stanu musi wykonać koordynator. Recenzja nie wymaga dodatkowych badań biologicznych ani treningu.
