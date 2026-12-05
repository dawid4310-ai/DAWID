# EVAR — zespół agentów w Cloudflare Free

[Panel zespołu](https://evar-agent-network.evar-agent-network-worker.workers.dev/) działa poza Maciem w osobnym obszarze **EVAR Research Free**. Plan Free ($0) potwierdzono w panelu 30.11.2026. Istniejące konto Paid pozostało bez zmian. Uprawnienia i prywatny klucz administracyjny zatwierdzono osobno; klucz nie trafia do publicznego kodu. Nie ma uprawnienia do rozliczeń, płatnego zastępstwa ani automatycznego podniesienia planu. Wyczerpanie bezpłatnego przydziału zatrzymuje pracę.

## Faktyczny wynik pierwszego cyklu

Osiem rzeczywistych wywołań przypiętego modelu `@cf/meta/llama-3.3-70b-instruct-fp8-fast` zapisano w D1, bez ponowień, naprawiania JSON lub zastępstwa. Audyt zapisów przeszedł. **Szkicu M2 nie przyjęto jako gotowej specyfikacji naukowej.** Brakowało wyboru jednostki niezależnej, właściwych kontrastów i rozdzielenia falsyfikatora od nierozstrzygającego braku istotności. Oryginały i krytykę zachowano w `virtual_lab/agent_network/`. Nie ponawiać zadania w celu uzyskania lepszego wyniku.

## Role i ograniczenia

Planista, bibliograf, projektant metod, trzech recenzentów (przyczynowość, ekspozycja, przenoszenie do EVAR), inżynier oraz koordynator używają tego samego modelu. Trzy recenzje otrzymują identyczny zamrożony pakiet zadania i metod, bez wzajemnych opinii. Wspólny model może mieć wspólne błędy; zgodność nie jest niezależną replikacją biologiczną.

Limit wynosi jedno zadanie i osiem rezerwowanych prób na dzień UTC, najwyżej jedno wywołanie AI na handler, 1024 tokeny wyjściowe na rolę, seed 20261130. Pełny request JSON ma najwyżej 23000 bajtów UTF-8. Zadania nie odtwarzają się od upływu czasu. Zegar co 30 minut sprawdza następny uprawniony krok; przy braku nowego zadania nie ma inferencji. Możliwe są opóźnienia i przerwy dostawcy.

D1 zapisuje atomową rezerwację i budżet przed AI. Oryginalne zadania, rezerwacje i wyniki są chronione przed nadpisaniem. Przerwane zadanie po 15 minutach otrzymuje stan wymagający oceny; nie jest ponawiane. Błąd oraz surowa odpowiedź pozostają zachowane. Fingerprint przypina model i cały protokół; zmiana profilu w środku zadania blokuje kontynuację. Brak zapisanego checkpointu blokuje AI.

Model nie wykonuje poleceń, nie pobiera publikacji i nie zmienia produkcyjnego kodu. Propozycje wymagają osobnego sprawdzenia. Pola `supports_claim`, `source_gate_open` i `clinical_cause_confirmed` pozostają false; kontrola struktury nie gwarantuje prawdziwości prozy. Istniejący GitHub v50 pozostaje jedynym właścicielem kwerendy PubMed. Nowy plik pomiarowy wymaga osobnego planu i właściwej bramki naukowej.

## Odczyt i faktyczne zdarzenia

GET `/` i `/status` są tylko odczytem. `checked_at_utc` oznacza czas odczytu, a `last_automatic_check` pochodzi z rzeczywistego handlera harmonogramu. Ręczny POST `/admin/step` wymaga prywatnego klucza i nie przyjmuje treści zadania; nie tworzy wpisu harmonogramu. Dziennik `cron_events` zachowuje także błąd lub brak nowego zadania. Awaria samego D1 może uniemożliwić zapis potwierdzenia, bez ponawiania kroku.

Pierwszy automatyczny przebieg 30.11.2026 o 20:30 UTC zakończył się przed AI: brakowało flagi `fetch_redirect_error`, wymaganej dla natywnego `redirect: 'error'` przy naszej dacie zgodności. Błąd zachowano. Flaga została dodana; rzeczywisty podgląd wersji i aktywna produkcja zwróciły 200 / `no_new_task` / `ai_called=false`. Nie osłabiono blokady przekierowań. Aktualne potwierdzenie automatycznego przebiegu należy odczytać z panelu i `deployment.json`.

## Testowanie

```sh
npm ci --ignore-scripts --no-audit --no-fund
node --test agents_cloudflare/test/*.test.mjs
python -m unittest discover -s tests -p test_agent_network.py
```

Testy lokalne używają D1/SQLite oraz atrapy AI, bez nowych rzeczywistych wywołań. Publiczny Workerd 1.20261127.1 i 1.20261129.1 nie obsługują nowej flagi, mimo jej obsługi przez produkcję Cloudflare. Nie zaliczać testu natywnego z flagą ani generowania typów, gdy emulator go odrzuca; szczegóły regresji i jawnego ograniczenia zapisano osobno. Node fetch nie zastępuje testu Workerd.

Historia wcześniejszych problemów przygotowania, testów i autoryzacji pozostaje w dokumentacji projektu oraz build_records. Wcześniejszy stan „niewdrożone / 0 wywołań” opisuje przygotowanie, nie aktualne wdrożenie. Konfiguracja wskazuje rzeczywiste, oddzielne konto i D1.

Źródła techniczne i zakres dostępu: `virtual_lab/agent_network/technical_sources.json`, w tym [oficjalna zmiana obsługi przekierowań](https://developers.cloudflare.com/changelog/post/2026-11-28-fetch-redirect-error/). Żaden test programu ani szkic agentów nie potwierdza przyczyny klinicznej.

## Ocena publikacji z kolejki

Panel udostępnia rejestr projektu pod `GET /queue-review`. Parametr `?pmid=` wybiera jeden wpis według identyfikatora z kolejki. Przy każdej publikacji zapisano identyfikatory, faktycznie dostępny materiał, lokalizację odczytu i zakres oceny. Osobno pozostaje status tożsamości względem niepełnego archiwum.

W nowych zadaniach bibliograficznych każda rola wypełnia krótkie pola dla wszystkich przekazanych PMID. Formularz dopuszcza propozycję kontroli identyfikatora i wskazanie materiału potrzebnego do sprawdzenia. W jednym zadaniu mieści się do czterech publikacji, a następne zadanie może powstać dopiero w granicach istniejącego harmonogramu i budżetu. Agent otrzymuje konkretną listę identyfikatorów. Publiczne `frozen_sources` w `/status` pokazuje źródła z pakietu zapisanego w D1. Późniejsze oceny projektu są dołączone osobno w `subsequent_project_reviews`. W starym pakiecie część identyfikatorów PMID mogła pozostać pusta.

Odrębne zadanie typu `measurement_review` musi mieć jawny wpis w zaufanej konfiguracji z identyfikatorem publikacji. Worker pobiera źródło, opis pomiaru i położenie tabeli lub wyniku z rejestru projektu z potwierdzoną zgodnością bibliograficzną oraz dostępem do pełnego tekstu, suplementu lub publicznych danych. Każda rola wskazuje ograniczenie do weryfikacji i konkurencyjne wyjaśnienie dla każdego źródła. Rejestr jest wynikiem przesiewu piśmiennictwa. Ocena gotowości do wniosku biologicznego lub klinicznego wymaga dalszej analizy.

Dotychczasowe zadania i ich odpowiedzi pozostają w D1. Ukończone zadania nie są odtwarzane. Rozpoczęty dawny formularz bibliograficzny wymaga osobnej oceny, a rejestr kolejki eliminuje ponowne zlecenia dla już sprawdzonych publikacji. Przy innym DOI dla zapisanego PMID formularz wymaga wyjaśnienia konfliktu. Uznanie alternatywnego PMID wymaga zgodności DOI i jawnego przypisania alternatywnego identyfikatora w rejestrze projektu. Pojemność D1, limit zapytań modelowych i źródło metadanych są opisane powyżej.
