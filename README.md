# EVAR — bezpłatny wariant GitHub Actions

Pakiet przygotowano dla publicznego repozytorium **`dawid4310-ai/DAWID`**. Ma wykonywać ograniczoną kontrolę publicznych metadanych także wtedy, gdy Mac jest wyłączony. To zadanie okresowe, nie stale działający serwer, nowe badanie biologiczne ani automatyczne rozstrzygnięcie przyczyn przecieków.

**[Ostatni zapis: stan, tematy i potrzebne pomiary](.evar-state/STATUS_PL.md)** — plik powstaje po pierwszej poprawnie utrwalonej kontroli, bez GitHub Pages i bez artifacts.

**Ten zapis nie potwierdza jeszcze wdrożenia ani wykonania w GitHub.** Opisane niżej testy przygotowawcze są lokalne. Kod i publiczne metadane zostały zatwierdzone przez właściciela. Publikacja wag sieci czeka na osobną zgodę po odrzuceniu automatycznej kontroli; nie zmieniamy formatu i nie trenujemy jako obejścia. Rzeczywiste wykonanie zostanie potwierdzone oddzielnie.

## Wyłącznie wariant bezpłatny

Workflow używa standardowego `ubuntu-latest` w publicznym repozytorium, bez płatnego workera Render, większego runnera, GitHub cache i `upload-artifact`. Nie tworzy Issues, nie wysyła poczty ani wiadomości. Używa jedynie standardowego tokenu Actions z prawem zapisu zawartości do tego repozytorium. Nie wymaga płatnego API ani własnych sekretów.

Nie zawiera aktywnego `render.yaml`, Dockerfile ani konfiguracji płatnej usługi. Wcześniejszy wariant Render pozostaje w oryginalnym lokalnym pakiecie jako niewybrany. Nie uruchamiaj go dla tego zadania. Bezpłatny zakres dotyczy wskazanego publicznego repozytorium i standardowego runnera; zmiana na repozytorium prywatne, większą maszynę lub płatny storage wymaga osobnej decyzji i nie jest częścią tego pakietu.

## Harmonogram i rzeczywisty zakres pracy

`.github/workflows/evar-metadata.yml` ma harmonogram `17 * * * *`, uruchomienie ręczne oraz push na `main` wyłącznie dla wskazanych ścieżek źródłowych. Zapis `.evar-state` nie znajduje się w filtrze push, więc własne commity stanu nie tworzą pętli. Nie ma sztucznego commita podtrzymującego aktywność ani mechanizmu obchodzenia ograniczeń GitHub.

Godzinowe uruchomienie odczytuje lokalny model i sprawdza termin monitora. **Nie wykonuje nowej kwerendy PubMed co godzinę.** Seed zachowuje najbliższy dopuszczalny dzień **2 grudnia 2026 r.**, początek okna **24 listopada 2026 r.**, minimum siedem dni między próbami i limit 30 rekordów. Pojedyncza kontrola dotyczy bibliograficznych tytułów, DOI i PMID; nie odczytuje artykułu, abstraktu, pełnego tekstu ani danych biologicznych. Nie uczy sieci na jej sugestiach i nie uruchamia ponownego treningu.

GitHub może opóźnić lub pominąć wykonanie harmonogramu. W publicznym repozytorium harmonogram może zostać wyłączony po **60 dniach bez aktywności**; wtedy właściciel musi go jawnie ponownie włączyć. `concurrency` ogranicza wykonanie do jednej aktywnej instancji i `cancel-in-progress: false` chroni już trwający cykl, ale GitHub nie gwarantuje zachowania wszystkich oczekujących wywołań ani ich kolejności. Nie obiecujemy pracy dokładnie o pełnej godzinie ani usługi 24/7.

Job ma limit 10 minut. Skrypt cyklu ogranicza proces workera do sześciu minut, zostawiając czas na zapis stanu. To nie chroni przed każdą nagłą awarią runnera ani przed twardym limitem całego zadania.

## Publiczny zakres danych

Kod, zamrożona wersja modelu, mapa hipotez i jawnie ograniczone metadane pochodzą z już przygotowanego pakietu. `bundle_origin.json` zapisuje identyfikację źródła i hashe skopiowanych plików. Nie kopiowano starego archiwum badań, danych pacjentów, pełnych artykułów, prywatnych not, sekretów ani profili klinicznych.

Wariant publiczny **nie zawiera kodu pluginu `vendor/`**. Koordynator dostarcza własny `cloud/pubmed_metadata.py`, a proces otrzymuje `EVAR_ENTREZ_HELPER` wskazujący ten plik. Lokalny tryb bez sieci może działać bez helpera; normalny tryb odrzuca brak jawnego helpera. Nie ma automatycznego powrotu do prywatnej lokalizacji pluginu.

Indeks DOI/PMID zawiera 902 aliasy i `complete=false`. Nieobecność identyfikatora w tym niepełnym indeksie pozostaje nierozstrzygnięta. Kontrola bibliograficzna może zapisać tytuł i sugestię tematu, zachowując `identity_review_required=true`. Nie uznaje takiej pozycji za nową niezależną publikację ani za dowód nowej przyczyny. Publiczny stan i logi zawierają bibliografię oraz robocze sugestie; nie dodawaj do nich prywatnych informacji.

## Trwały stan i ochrona przed nadpisaniem

1. `actions/state_git.py prepare` pobiera najnowszy `main`, sprawdza obecność źródłowego commita w jego historii i przywraca **wyłącznie** `.evar-state`. Jeśli od checkoutu zmienił się kod albo inny plik spoza stanu, zadanie kończy się błędem i wymaga uruchomienia najnowszych źródeł. Przesunięcie lokalnego rodzica commita obejmuje tylko wcześniej sprawdzoną zmianę stanu.
2. `actions/run_cycle.py` odtwarza JSON do katalogu roboczego poza pakietem i uruchamia pojedynczy proces `execute_cycle.py`, wykorzystujący blokadę i układ katalogów workera. Gdy stan już istnieje, seed go nie resetuje. Wagi i źródła pozostają bez zmian; chwilowe dowiązania do stanu są usuwane po cyklu.
3. **Przed każdym rzeczywistym `esearch` i `esummary`** fetch-wrapper najpierw kopiuje dozwolony stan z zapisanym przez monitor `attempt_reserved` oraz następnym terminem i wymaga udanego commit/push. Dopiero potem może wykonać HTTP. Nieudany checkpoint blokuje żądanie. Nagła utrata runnera po wysłaniu żądania pozostawia więc na zdalnym `main` rezerwację; kolejny cykl zachowa termin i oznaczy przerwaną próbę, zamiast wykonać ją ponownie co godzinę.
4. Po poprawnym cyklu **i po zwykłym błędzie monitora** skrypt kopiuje do `.evar-state` tylko dozwolone pliki: bieżące JSON, publiczne incoming, ograniczone rachunki zapytań i stronę `STATUS_PL.md`. Nie kopiuje locków, wag, pycache ani powielonych archiwów inference.
5. Krok zapisu ma `always()` po udanym przygotowaniu. Ponownie pobiera `main`, sprawdza wszystkie zmienione ścieżki i wysyła zwykły commit wyłącznie `.evar-state`. Nie używa force push ani pustego commita. Każda równoległa zmiana `main` powoduje jawną odmowę nadpisania. Wyścig po końcowej kontroli kończy się odmową zwykłego push. Udane własne checkpointy aktualizują lokalny kontekst bazowego commita.

**Granica gwarancji:** końcowy wynik nie zostanie utrwalony przy niedostępności GitHub, odebraniu uprawnień, konflikcie, nagłym przerwaniu procesu lub twardym limicie zadania. Taki wynik jest błędem workflow, nie udaną kontrolą. Przed wysłanym HTTP musi już istnieć zdalna rezerwacja, więc może zostać utracona odpowiedź, ale nie powinien zostać cofnięty jej termin. Ręczne usunięcie lub cofnięcie zdalnego stanu unieważnia tę ochronę. Skrypt nie nadpisuje zdalnego stanu w celu ukrycia konfliktu.

Stan ma jawne ograniczenia: 2 MB na plik i 24 MB łącznie. Oprócz JSON dozwolona jest wyłącznie wygenerowana strona `STATUS_PL.md`, z ucieczkowaniem tytułów jako tekstu Markdown. Przekroczenie wymaga jawnego uporządkowania danych; nie włącza płatnego storage ani automatycznej likwidacji archiwum. Trwałe commity są historią rzeczywistych kontroli, a nie mechanizmem podtrzymywania aktywności.

Przy kopiowaniu błędy operacyjne zachowują flagę/typ, ale pola `error`, `last_error`, `stderr` i `traceback` nie publikują oryginalnej diagnostyki mogącej zawierać ścieżki runnera. Tytuły publikacji są odrębnymi publicznymi metadanymi. Nie należy dodawać prywatnych treści do pola tytułu lub innych pól bibliograficznych.

## Odczyt wyniku

Job summary pokazuje wersję, liczbę hipotez, rzeczywistą zapisaną metrykę reguły sugestii, kolejkę, nierozstrzygnięte tożsamości, zdrowie i termin następnej kwerendy. Obecna mapa ma 18 kart, a macro F1 reguły dla wszystkich prac testowych wynosi około **0,4901**; skrypt odczytuje te liczby z wyniku, nie wpisuje ich na stałe jako sukces. Dwa małe tematy miały F1 równe zero. Sugestie zawsze wymagają przeglądu.

Po udanym commicie dostępne są `.evar-state/public_summary.json`, `state/latest.json` i `state/metadata_monitor.json`. Ich odnośniki w summary nie dowodzą, że krok zapisu już się powiódł — należy sprawdzić wynik tego kroku. Liczniki pending i kolejki mogą odnosić się do tych samych rekordów.

`worker_ready` oraz `topic_suggestions` są logami procesu, nie potwierdzeniem klinicznym. Samo środowisko Actions nie nadaje bramkom wartości true i nie dowodzi niezależnie działającego wdrożenia. Nie jest to publiczny serwer HTTP ani synchronizacja lokalnego panelu na Macu.

## Lokalna kontrola bez sieci

Na **kopii pakietu**, z dostępnymi lokalnie NumPy 2.4.4 i Requests 2.34.2:

```sh
python3 -B actions/run_cycle.py --repo . --data-dir /tmp/evar-actions-test-data --no-network
```

Polecenie zapisuje techniczny stan kopii w `.evar-state`; nie pobiera PubMed, nie trenuje i nie wysyła commita. Skrypty `state_git.py` służą rzeczywistemu workflow; nie uruchamiaj ich przeciw zdalnemu repozytorium tylko w celu testu lokalnego.

Oficjalne Actions v7 przypięto pełnymi SHA przekazanymi po weryfikacji przez koordynatora. W ramach przygotowania podagent nie sprawdzał ich ponownie w sieci. Pakiet nie deklaruje rzeczywistego wykonania GitHub Actions, dopóki koordynator nie zweryfikuje uruchomienia i zapisanego stanu.

## Stan publikacji tego commita

Repozytorium zawiera kod i publiczne metadane. Wagi modelu oraz aktywny workflow nie są jeszcze opublikowane: czekają na odrębną zgodę właściciela dotyczącą artefaktu wag po odrzuceniu automatycznego przeglądu. Nie wykonujemy ponownego treningu ani innej formy publikacji jako obejścia. Na tym etapie analiza na GitHub nie jest uruchomiona.
