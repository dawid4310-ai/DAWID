# Trwałe potwierdzenia automatycznych kontroli

Publiczny checked_at_utc jest czasem odczytu panelu. Osobne last_automatic_check pochodzi zrzeczywistego scheduledhandlera i zawiera planowany/startowy/końcowyczas, wynik, rolę, flagępróbyAI i bezpiecznykod błędu. Końcowy wpis jest niezmienny; braknowegozadania również ma zapis, bez nowejinferencji. AwariaD1 może uniemożliwićpotwierdzenie i nie uruchamiaretry. Samzapis nie dowodzi ciągłejdostępności ani jakości naukowej.

Przed wdrożeniem zastosować migrations/0001_cron_receipts.sql do przypiętejbezpłatnejD1. Nie zmienia tooryginalnychrezerwacji, wyników, modelu, profilu, budżetu lub kolejkiPubMed.

Weryfikacja30.11.2026:19/19lokalnychtestówWorker/D1z atrapąAI(przedwrożeniem); dotychczasowe16plus3:braknowegozadania/GETbezmutacji, błądhandlerabezretry/sanetyzacja/immutability oraz błąd zapisu wyniku po rozpoczęciu wywołania. Nowe rzeczywisteAIcalls0. Pierwsze8wywołań pierwotnegoM2jużzachowano; ta poprawkaichniepowtarza. Pierwsze automatyczne zdarzenie nadal oczekuje na swój termin i zapis.
