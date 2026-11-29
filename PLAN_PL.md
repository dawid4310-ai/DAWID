# Plan wariantu GitHub Actions — zapis przed kontrolami

Data: 29 listopada 2026 r. Zakres: przygotowanie lokalnego pakietu dla publicznego `dawid4310-ai/DAWID`, wyłącznie standardowe darmowe wykonania GitHub Actions. Żadnego wdrożenia, zewnętrznej mutacji, nowego pobrania PubMed, uczenia ani symulacji medycznej podczas przygotowania.

Źródłem jest istniejący, jawnie ograniczony pakiet `/private/tmp/evar_v50_deployment_20261129_v1`. Pliki źródłowe pozostają niezmienione. Wariant Render zachowuje się w tym źródle jako niewybrany; nowy katalog nie zawiera aktywnego `render.yaml` ani zlecenia płatnej usługi.

## Wykonanie

- Harmonogram `17 * * * *`, ręczne `workflow_dispatch`, a także push na `main` ograniczony do ścieżek kodu, modelu, mapy, publicznych wejść, seeda i workflow. Własne commity `.evar-state` nie uruchamiają kolejnej kopii.
- Jedna grupa współbieżności, `cancel-in-progress: false`, `ubuntu-latest`, Python 3.14, NumPy 2.4.4, Requests 2.34.2, limit zadania 10 minut. Bez cache pip i bez `upload-artifact`; bez Issues, poczty i komunikatorów.
- Przed cyklem sprawdzenie źródłowego commita względem najnowszego `main` i przywrócenie wyłącznie `.evar-state` z tej gałęzi. Stan przeżywa restart; seed służy tylko przy braku stanu.
- Jeden `cloud_worker --once`, z katalogiem danych poza pakietem. Dodatkowa opcja `--no-network` służy kontroli lokalnej. Bez automatycznego treningu. Harmonogram godzinowy nie znosi tygodniowego ograniczenia zapytań monitora.
- Po cyklu również zakończonym błędem zapis dozwolonych małych plików JSON stanu; bez locków i dowiązań. Zarezerwowany przed połączeniem termin nie może zostać zgubiony przez zwykły błąd monitora.
- Przed commitem sprawdzenie dozwolonych ścieżek i braku zmian źródeł. Przed wysłaniem ponowne sprawdzenie zdalnego stanu. Żadnego force push ani nadpisywania równoległej zmiany stanu. Konflikt jest jawnym błędem, nie udanym utrwaleniem.
- Podsumowanie zadania zawiera wersję, mapę, rzeczywisty audyt polityki sugestii, zdrowie, kolejkę, nierozstrzygnięte tożsamości, termin i odnośniki do publicznego stanu. Sugestia tematu nie oznacza przyczyny.

## Zamierzone kontrole lokalne

1. Składnia Python i struktura workflow bez kontaktu z GitHub.
2. Rzeczywisty pojedynczy odczyt zamrożonego modelu na kopii pakietu przez `--no-network`; restart bez resetu seeda i bez treningu.
3. Test kontrolowanej awarii monitora na technicznej atrapie: zachowanie zarezerwowanego terminu i jawnego kodu niepowodzenia. Brak połączenia sieciowego.
4. Kontrola zakresu stanu, braku locków, obcych zmian i pętli wyzwalania. Lokalny Git może służyć sprawdzeniu konfliktu i ograniczonego commita; żadnego zewnętrznego remote.

Nie będzie deklaracji sprawdzonego działania Actions, Docker build, uruchomionej usługi ani niezawodnego terminu. README opisze możliwe opóźnienia i pomijanie harmonogramu, ograniczoną kolejkę GitHub oraz wyłączenie harmonogramu po 60 dniach bez aktywności. Brak mechanizmu sztucznego podtrzymywania aktywności.

## Uzupełnienie przed kontrolami: helper i przypięcie Actions

Publiczny wariant nie zawiera kodu `vendor/` z pluginu o nieustalonej licencji redystrybucji. Koordynator przygotowuje własny `cloud/pubmed_metadata.py`, zgodny z ograniczonym interfejsem bibliograficznym; `EVAR_ENTREZ_HELPER` wskazuje wyłącznie ten plik. Kontrole `--no-network` nie wymagają jego wykonania ani obecności. Nie zmienia to harmonogramu, bramek ani wag.

Koordynator zweryfikował oficjalne tagi v7 i przekazał pełne SHA: checkout `3d3c42e5aac5ba805825da76410c181273ba90b1`, setup-python `6d4fd22b20465ccc0f7354476588e8df7c9ca0e0`. Workflow przypina te SHA. Podagent nie wykonywał dodatkowej kwerendy ani sprawdzenia sieciowego.

Na życzenie koordynatora trwały zestaw obejmie też jedną czytelną stronę `.evar-state/STATUS_PL.md`, wygenerowaną wyłącznie z tego samego publicznego stanu. Nie wymaga Pages ani artifacts. Tytuły i inne wartości zewnętrzne są ucieczkowane jako zwykły tekst Markdown; strona pokazuje datę, tematykę, nierozstrzygnięte tożsamości i pomiary z istniejącej mapy. To jedyny dozwolony plik stanu inny niż JSON.

## Uzupełnienie przed kontrolami: rezerwacja przed HTTP

Sam końcowy zapis nie zabezpiecza przed nagłą utratą runnera po wysłaniu zapytania. Dlatego pojedynczy cykl wywołuje `runtime.tick` i `monitor.poll_if_due` przez jawny fetch-wrapper. Przed każdym `esearch` i `esummary` musi on skopiować dozwolony stan z zapisanym już `attempt_reserved` i wykonać poprawny commit/push. Dopiero potem przekazuje żądanie do `monitor.request`. Niepowodzenie zapisu blokuje HTTP. Po swoim commicie aktualizuje bazowy commit kontekstu, aby umożliwić drugi checkpoint i zapis końcowy. Zachowanie rezerwacji po utracie runnera będzie sprawdzane wyłącznie na lokalnym repozytorium i atrapach HTTP.
