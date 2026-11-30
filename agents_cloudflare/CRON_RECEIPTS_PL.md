# Potwierdzenia automatycznych kontroli

`checked_at_utc` oznacza czas odczytu panelu. Osobne `last_automatic_check` pochodzi z rzeczywistego handlera harmonogramu: planowany czas, start, koniec, wynik, rola, próba AI i kod błędu. Końcowy wpis jest niezmienny. Brak nowego zadania także pozostawia zapis, bez nowej inferencji. GET i ręczny admin step nie tworzą wpisu harmonogramu. Awaria samego D1 może uniemożliwić zapis; nie uruchamia ponowienia kroku.

Przyrostowa migracja `migrations/0001_cron_receipts.sql` została zastosowana do oddzielnej bezpłatnej D1 przed wdrożeniem. Nie zmieniła oryginalnych zadań, rezerwacji, wyników, modelu, profilu, budżetu ani właściciela PubMed. Porównanie poprzednich wierszy potwierdziło ich identyczność.

Przed wdrożeniem dziennika przeszło 19 testów Worker/D1 z atrapą AI i 16 testów Python. Pierwszy rzeczywisty cron 30.11.2026 o 20:30 UTC wykazał jednak błąd natywnego fetch: testy używały wstrzykniętego metadataLoader i nie obejmowały tej granicy. Zapisał handler_error / ai_called=false. Dodano wymaganą flagę fetch_redirect_error, zachowując redirect:error. Cloudflare przyjęło konfigurację, a rzeczywisty podgląd wersji i aktywna produkcja przeszły ścieżkę kolejki bez nowej AI. Stary błędny wpis zachowano.

Rozszerzona regresja: 22 testy Worker, z czego 21 PASS, 0 FAIL i 1 jawny SKIP; dodatkowo 16 testów Python PASS. SKIP dotyczy lokalnej pozytywnej ścieżki z nową flagą, której publiczny Workerd jeszcze nie implementuje. Zobacz FETCH_REDIRECT_REGRESSION_PL.md. Ręczna kontrola produkcji nie zastępuje kolejnego automatycznego eventu; bieżący wynik jest w panelu i deployment.json. Łączna liczba rzeczywistych wywołań modelu pozostaje osiem.
