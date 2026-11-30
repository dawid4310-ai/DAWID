# EVAR v51 — zespół agentów w bezpłatnej chmurze

[Panel zespołu](https://evar-agent-network.evar-agent-network-worker.workers.dev/) działa w osobnym obszarze **EVAR Research Free**. Plan Free ($0) potwierdzono w panelu 30.11.2026. D1 i harmonogram co 30 minut są wdrożone. OAuth obejmuje wyłącznie ten obszar, bez uprawnienia do rozliczeń. Użytkownik osobno zatwierdził zakresy, zapis prywatnego ADMIN_SECRET i scalenie PR #1. Klucz nie jest publikowany; dotychczasowe konto Paid pozostało bez zmian.

## Pierwszy rzeczywisty cykl

Wykonano osiem wywołań modelu `@cf/meta/llama-3.3-70b-instruct-fp8-fast`, po jednym na rolę, bez ponowień, naprawiania JSON lub zastępstwa. Każde zwróciło strukturalnie poprawny szkic. Spójny eksport D1 zawiera jedno zadanie, osiem rezerwacji, osiem wyników i jeden budżet dnia. Niezależny audyt potwierdził profil, limity, kompletność request/raw/outcome oraz identyczne pakiety trzech recenzji bez wzajemnych opinii. Eksport nie dowodzi chronologii sieciowej ani trwałości platformy we wszystkich awariach. Oryginalne wiersze po migracji dziennika pozostały identyczne.

## Ocena treści: szkic M2 wymaga poprawy

Szkicu nie przyjęto jako gotowej specyfikacji doświadczenia lub rejestru. Jednostka niezależna jest listą typów identyfikatorów; brakuje jej wyboru oraz mapy zagnieżdżenia i parowania. Falsyfikator „brak zmiany” pokrywa się z „brakiem istotnych zmian” opisanym jako wynik nierozstrzygający. Brak precyzyjnego kontrastu, oddzielnych porównań utraty AHR i rescue, kontroli zaangażowania celu, warunkowego urazu ALBO jednego składnika oraz mostu do drogi krwi, Q i ciśnień po EVAR. Trzy recenzje powtarzają podobne uwagi i nie wykrywają głównych braków. To zaobserwowana słabość treści mimo poprawnego JSON. Oryginały i niezależna krytyka są zachowane; zadania nie ponowiono dla lepszego wyniku.

## Harmonogram i wykryta awaria

Niezmienny dziennik cron_events rozdziela czas odczytu panelu od rzeczywistego automatycznego przebiegu. Wdrożenie dziennika poprzedziło 19 testów Worker/D1 oraz 16 testów Python; Linux CI 46505085511 przeszedł. Przyrostowa migracja nie zmieniła poprzednich wyników.

Pierwszy rzeczywisty event, 30.11.2026 o 20:30:38 UTC, zapisał handler_error / ai_called=false. Diagnostyka odtworzyła brak flagi fetch_redirect_error wymaganej dla natywnego redirect:error przy dacie zgodności 2026-11-30. Oficjalny changelog potwierdza konieczny opt-in przed 22.12.2026. Flagę dodano bez osłabiania blokady przekierowań. Cloudflare przyjąło wersję af420711-dfbf-4b65-a48a-a735b19bb6e0; prawdziwy podgląd wersji i aktywna produkcja o 20:40 UTC poprawnie pobrały kolejkę: 200 / no_new_task / ai_called=false. Stary błędny wpis pozostał zachowany. Harmonogramu nie zmieniono dla uzyskania świeżego czasu.

Publiczny lokalny Workerd w wersjach 27 i 29 listopada nie rozpoznaje nowej flagi, także podczas generowania typów. Jest to jawna luka emulatora, nie zaliczony test. Test regresji musi zachować rzeczywistą konfigurację i wyraźnie oznaczyć nieobsługiwany przebieg; Node fetch nie zastępuje Workerd. Potwierdzenie produkcyjne dotyczy rzeczywistej ścieżki pobierania, a ręczny smoke nie jest automatycznym eventem. Aktualny ostatni event i wynik weryfikacji są zapisane w deployment.json.

## Zakres i granice

Limit: jedno nowe zadanie i osiem prób na dzień UTC, 1024 tokeny na rolę, seed 20261130. Zegar sprawdza kolejkę; identyczne zadanie nie jest ponawiane. Dalsza inferencja wymaga nowego dopuszczonego zadania lub zmiany kolejki. Wspólny model może mieć wspólne błędy. Propozycje kodu nie są automatycznie wykonywane. Brak nowych materiałów oznacza brak dalszej inferencji. Po wyczerpaniu bezpłatnego przydziału następuje wstrzymanie, bez upgrade lub płatnego zastępstwa; nie obiecujemy nieprzerwanej dostępności.

Pierwsze zadanie korzysta tylko z wcześniejszych syntez i bramek. PubMed ma nadal jednego właściciela, GitHub v50: najwcześniej 2.12.2026, początek okna 24.11 UTC. Nowe kwerendy, analizy raw, symulacje medyczne, kalibracje i trening: zero. Przyczyna kliniczna pozostaje nieustalona. PR #1 scalono po osobnej zgodzie użytkownika. Poprawka dziennika i zgodności jest w PR #2; jej scalenie wymaga osobnego polecenia.

## Zachowane błędy operacyjne

Początkowy D1 create zwrócił błąd 10000, gdy OAuth nie obejmował nowego konta. Odnowienie zatwierdzonych zakresów tylko dla EVAR Free rozwiązało problem. Pierwsza próba wdrożenia wymagała workers_scripts:write; po osobnej zgodzie wdrożenie powiodło się. Pierwszy zapis ADMIN_SECRET oraz próba scalenia PR #1 zostały zatrzymane przez automatyczny przegląd i wykonane dopiero po osobnej zgodzie. Nie obchodzono blokad. Początkowy błąd TLS nowego adresu ustąpił po aktywacji; weryfikacji TLS nie wyłączano. SELECT przez wrangler --file zwrócił podsumowanie importu, nie dane; spójny wynik odczytano przez --command. Wcześniejsze niepowodzenia testów i autoryzacji pozostają w build_records, wraz z pierwszym błędem harmonogramu i ograniczeniem emulatora.
