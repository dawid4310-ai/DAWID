# Niezależny audyt pierwszego rzeczywistego cyklu D1

W dostarczonym spójnym eksporcie pierwszego cyklu potwierdzono **1 zadanie,8 rezerwacji,8 zaakceptowanych strukturalnie szkiców i1 wiersz budżetu; brak wykrytych niezgodności lub oczekujących odpowiedzi**. Zapisane czasy rezerwacji poprzedzają odpowiednie wyniki, a każdy request i prompt istnieje. Model 70b, profil 9a94f74dfb1b546b1cd2b54aff5062b91ec3d23798803a26fe16c75e031e3abc, kolejność ról, seed 20261130 i max 1024 są zgodne. Dzienne rezerwacje wynoszą 8/8 dla jednego zadania UTC.

Trzej recenzenci mają identyczne bajtowo pakiety user: ten sam zamrożony task i szkic metod, bez wzajemnych recenzji. Przyjęte evidence_id pochodzą z białej listy. Chronione flagi przyczyny/bramek/wsparcia dowodu pozostają false. To osiem ról jednego modelu, więc ich odpowiedzi są skorelowane.

Wynik: `d1-independent-audit.json`. Skróty wejścia, audytora i profilu: `d1-independent-audit-receipt.json`. Eksportu źródłowego nie zmieniono. Audytor nie odczytał tokenów/sekretu, nie wywołał AI lub zewnętrznego API i nie zmienił produkcji.

Same wiersze JSON i ich czasy nie dowodzą kolejności rzeczywistego HTTP ani trwałości transakcji przed AI. Nie walidują prozy modelu, poprawności planu medycznego, planu Free/zużycia całego konta, wykonania cron ani przyczyny klinicznej. Brak task_blocks w zakresie czterech tabel nie pozwala ocenić blokad bez rezerwacji. Do niezależnego audytu działania służą osobno odczyt kodu oraz testy rezerwacji D1; to również nie walidacja biologiczna.

## Użycie na kolejnych dostarczonych eksportach

```sh
python3 audit_d1_export.py d1-snapshot.json --output NOWY_PLIK_RAPORTU.json
```

Wymagany JSON ma cztery jawnie nazwane tablice: tasks,jobs,outcomes,budget_days; obsługiwany jest też obiekt tables zawierający te nazwy. Alternatywnie można przekazać cztery per-table wyniki Wrangler --json:

```sh
python3 audit_d1_export.py --tasks tasks.json --jobs jobs.json --outcomes outcomes.json --budget-days budget_days.json --output NOWY_PLIK_RAPORTU.json
```

`--expected-profile` pozwala wskazać inny jawnie zamrożony publiczny profil przy przyszłym zatwierdzonym wdrożeniu; domyślnie używany jest sąsiedni audit_expected_profile.json z tego wdrożenia. Audyt nie odgaduje brakujących tabel i niczego nie pobiera. Wynik niepełnego cyklu ma status valid_records_so_far_incomplete, a nie zaliczenie 8 ról. Istniejącego pliku raportu nie nadpisuje. Kod wyjścia 0 oznacza spójność obserwowanych rekordów (ewentualnie niepełnych), 2 znalezione niezgodności, 1 błąd wejścia/audytora.
