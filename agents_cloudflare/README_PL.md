# EVAR — sieć agentów Cloudflare

## Stan wdrożenia 30.11.2026

Program wdrożono w osobnym obszarze **EVAR Research Free**, po potwierdzeniu Free $0 Current plan. [Panel zespołu](https://evar-agent-network.evar-agent-network-worker.workers.dev/). D1 ma zastosowany schemat, harmonogram sprawdza kolejkę co30min. Klucz administracyjny jest wCloudflare, bez publikacji wartości. Zgody na zakresy i klucz udzielono jawnie; rozliczenia nie są objęte uprawnieniami. Pierwszy rzeczywisty cykl8ról został wykonany i zapisany; audyt techniczny przeszedł. Ocena merytoryczna odrzuciła szkicM2 jako gotową specyfikację: wymaga konkretnych jednostek i kontrastów oraz rozdzielenia falsyfikatora od nierozstrzygającego ns. Szczegóły w `virtual_lab/agent_network/deployment.json` i `FIRST_CYCLE_REVIEW_PL.md`. HTTPS działa z weryfikacjąTLS. Pierwsze automatyczne zdarzeniecron jeszcze nieweryfikowane.

PlanFree jest granicą finansową: bez upgrade, karty lub płatnego fallback. Po wyczerpaniu przydziału wstrzymanie. Konfiguracja przypina wyłącznie nowe konto; istniejące Paid niezmienione. Nie gwarantujemy punktualnych zdarzeń ani bezprzerwowej dostępności dostawcy.

## Historia przygotowania pakietu


**Nie wdrożono tej usługi. Rzeczywiste wywołania modelu:0.** Pakiet zawiera działający lokalnie test orkiestracji i trwałego D1 z atrapąAI. Zdalna autoryzacja/wdrożenie i kontrola planu konta pozostają niewykonane. `FREE_PLAN_VERIFIED=false` blokuje wszystkie rezerwacje/inferencję.

Osiem ról tego samego modelu `@cf/meta/llama-3.3-70b-instruct-fp8-fast`: planner, evidence_curator, methods_designer, reviewer_causal, reviewer_exposure, reviewer_translation, developer, coordinator. Wyniki są roboczymi tekstami do oceny. Trzy recenzje używają identycznego pakietu użytkownika task+methods, bez wcześniejszych recenzji; wspólny model oznacza skorelowane błędy. Zgodność nie jest replikacją biologiczną lub potwierdzeniem przyczyny.

Najwyżej jeden modelcall na wywołanie handlera,8rezerwowanych prób i1obsługiwanytask na dzieńUTC. Dwa odrębne zdarzenia mogą przejść do różnych ról, jeśli poprzednia już się zakończyła; ta sama rola zadania nigdy nie jest ponawiana. Zadania nie regenerują się przy upływie godziny. Bakedtasks pochodzą z zatwierdzonego kodu; późniejsza kolejka metadanych używa stałego publicznego URL istniejącego monitora, bez drugiego PubMed lub pobierania artykułów. Prawda, nowość źródła i bramka naukowa nie wynikają z metadanych ani modelu.

D1 przechowuje atomową rezerwację i budżet przed `env.AI.run`. Wygrywa jeden nonce dla(task_digest,role). Trigger chroni oryginalne zadanie/rezerwację/raw/outcome przedUPDATE/DELETE. Brak potwierdzonego checkpointu oznacza brakAI. Przerwana rezerwacja po15min zostaje interrupted_awaiting_review; błąd i raw zachowane, bez naprawyJSON, ponowień lub płatnego fallback. Fingerprint obejmuje model, pełny protokół,1024tokens,seed20261130,limit23000B i politykę zwięzłości. Zmiana profilu w środku taska blokuje kontynuację.

Cały requestJSON ma≤23000UTF8bajtów, max1024outputtokens; przekroczenie blokuje task PRZED rezerwacją/AI, zachowując pełne wcześniejsze szkice. Koordynator dostaje wszystkie wcześniejsze pełne wyjścia. Rozmiar i maksymalna liczba własnych calli dają konserwatywne oszacowanie poniżej ok.6.6kneurons/d; nie jest to gwarancja rozliczeniowa, inne aplikacje mogą zużywać ten sam przydział. **Brak opłat wymaga potwierdzonego WorkersFree i braku upgrade/płatnych fallback.** Sama flaga konfiguracyjna nie jest dowodem planu. Na WorkersFree przekroczenie przydziału skutkuje błędem, a na Paid może kosztować. Nie zmieniać planu dla utrzymania pracy.

Model nie ma narzędzi sieciowych ani wykonywania poleceń. Nie zmienia kodu, równań, wag, klinicznych bramek lub zgód. Wszystkie wyjścia wymuszają supports_claim=false, source_gate_open=false, clinical_cause_confirmed=false; to kontrola struktury, nie gwarancja prawdziwości prozy. Metody wymagają kontrastu, niezależnej jednostki, chronologii, wymaganych pomiarów, konkurencji, falsyfikatora i wyniku nierozstrzygającego. Recenzent wymaga kontrargumentu, brakującego pomiaru i poprawki; nie ma werdyktu„approved”.

GET `/` i `/status` nie inicjują zadania, inferencji lub wpisuSQL. Publiczne statystyki: maks.50tasks,5ostatnich z pełnymi outputami; starsze nie są nadpisane. POST `/admin/step` wymaga sekreta min32znaki i nie przyjmuje treści zadania. Cron może wykonać jedną następną rolę co30min przy nowym uprawnionym zadaniu; opóźnienia i dostępność dostawcy pozostają ograniczeniem. Panel lokalny pokazuje jawnieLOCAL_PREVIEW_NOT_DEPLOYED i0rzeczywistychcalls.

## Walidacja i historia

`CHECK_5.log`:11/11testów lokalnego Miniflare5/D1 passed (3.11s), AI wyłącznie atrapa. Sprawdzono trwały SQL/CAS, osiem ról, współbieżność, budżet UTC, brakAI przy błędziecheckpointu, terminalne błędy/provider/ID/claim/truncation, oryginalne raw, brak ponowień, przerwanyjob, izolacjęrecenzji iGETbezmutacji. To nie rzeczywista inferencja, kontrola jakości medycznej lub chmurowej dostępności.

Zachowano wcześniejsze niepowodzenia: początkowo adapter Miniflarev5 wymagał konwersji konfiguracjiv4; CHECK2 pełny bundle podscriptPath nie startował z internalerror, natomiast te same bytes jako inline script działały. CHECK3 D1exec jest line-oriented i nie przyjął multiline schema; harness przekazuje teraz kompletne oryginalne SQLstatements. CHECK4 zbyt mocny test wymagał1globalcall dla2równoczesnychtriggerów; poprawiono go na rzeczywisty warunek: żadnej podwójnej roli i najwyżej1call/handler. Nie obniżono ochrony budżetu lub nonce. Nie udowodniono wyłącznej przyczyny błędu ładowania ścieżki poza tą obserwacją.

Wrangler4.169.1 `deploy --dry-run` passed:91.70KiB/gzip25.31KiB przed ostatnią lokalną etykietąpreview. To budowa pakietu, nie zdalny deploy. D1ID samych zer to placeholder, nigdy rzeczywista baza. Konfiguracja konta/sekretów/migracji wymaga osobnego wykonania po wymaganej autoryzacji. Pliki testowe i node_modules nie są Workerentrypoint; lokalny symlinknode_modules służy wyłącznie sesji, nie publikować go.

Uruchomienie lokalnego podglądu bezAI, po sprawdzeniu wolnego portu:

```sh
node test/serve_local.mjs --port 8767
```

Testy wymagają zainstalowanych przypiętych devDependencies zpackage.json; Node24 lub wspierany nowszy, `npm test`. Preview ma brakbindingAI, braksekretów, zakazwyjściowychfetchów, tylko zatwierdzonezadania wstaniepending. Nie jest obejściem zdalnej autoryzacji.

Źródła odczytane30.11.2026: [WorkersAI binding](https://developers.cloudflare.com/workers-ai/configuration/bindings/), [JSONmode](https://developers.cloudflare.com/workers-ai/features/json-mode/), [model70b](https://developers.cloudflare.com/workers-ai/models/llama-3.3-70b-instruct-fp8-fast/), [WorkersAIpricing](https://developers.cloudflare.com/workers-ai/platform/pricing/), [D1atomicbatch](https://developers.cloudflare.com/d1/worker-api/d1-database/), [D1pricing](https://developers.cloudflare.com/d1/platform/pricing/), [Workersbestpractices](https://developers.cloudflare.com/workers/best-practices/). Aktualne typy@cloudflare/workers-types5.20261129.1 i lokalny schemas/runtimeWrangler4.169.1 odczytano przy integracji. Nie użyto wycofanych GitHubModels ani płatnego nowegoHFSpace.
