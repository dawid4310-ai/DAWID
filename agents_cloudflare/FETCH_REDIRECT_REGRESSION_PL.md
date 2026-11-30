# Wynik ograniczonej regresji native fetch

30.11.2026. Najpierw sprawdzono Workerd 2026-11-29; następnie przywrócono oryginalny lockfile z Workerd 2026-11-27 i ponowiono cały zestaw. Obie wersje mają tę samą lukę obsługi flagi. Miniflare 5.20261127.1-beta. Bez usług zdalnych i bez rzeczywistej AI.

Pełny zestaw: 22 testy, 21 PASS, 0 FAIL, 1 SKIP. Dotychczasowe 19 testów nadal PASS. Log: native-fetch-regression-final.log.

Nowy test konfiguracji odczytuje rzeczywiste wrangler.jsonc, wymaga flagi fetch_redirect_error oraz zachowania redirect:'error' w metadata_ingest.js. Kontrfaktyczny natywny test usuwa tylko tę flagę z profilu testowego: kończy osiem ról na lokalnym D1 i atrapie AI, po czym wchodzi przez produkcyjny adminendpoint w domyślny metadataLoader. Wynik to 503/Invalid_redirect_value przed kontrolowanym outbound; zero żądań outbound, licznik AI nadal osiem, osiem oryginalnych wyników bez zmian.

Sam natywny Workerd odrzuca pełny profil konfiguracji komunikatem „No such compatibility flag: fetch_redirect_error”. Dlatego pozytywny test JSON 200 oraz odmowy śledzenia przekierowania pozostaje jawnie SKIP przed startem Workera. Nie wykonano tych dwóch lokalnych sprawdzeń i nie przedstawiono ich jako zaliczonych. Harness zachowuje je do uruchomienia w zgodnym emulatorze; przechwytuje wszystkie żądania lokalną usługą i nigdy nie podmienia native fetch na Node fetch. Potwierdzenie wdrożonej naprawy produkcyjnej jest odrębnym materiałem rodzica.

Pierwszy przebieg nowej regresji zachowano w native-fetch-regression-workerd29.log: test kontrfaktyczny miał zbyt ścisłą asercję na nazwę flagi w sanetyzowanym komunikacie. Rzeczywisty starszy engine zwraca inny, ucięty tekst. Skorygowano wyłącznie asercję do stwierdzonej klasy Invalid_redirect_value; nadal wymaga się zera outbound i braku dodatkowej AI. Wpisy produkcyjnego crona, wyniki M2, profil modelu, zadania i budżety nie były edytowane.

Zmiany: agents_cloudflare/test/native_fetch.test.mjs oraz agents_cloudflare/test/native_fetch_entry.js. Bez zmian runtime JS, konfiguracji i zależności. Override 29 nie zapewnił obsługi flagi; oryginalne zależności zostały przywrócone. Finalny zestaw na przypiętej wersji 27: 21 PASS, 0 FAIL, 1 SKIP; Python: 16 PASS. Dowód naprawy produkcji jest osobny: wersja af420711-dfbf-4b65-a48a-a735b19bb6e0, rzeczywisty podgląd wersji i aktywna produkcja zwracają 200/no_new_task/ai_called=false. Ręczny smoke nie jest przebiegiem harmonogramu.
