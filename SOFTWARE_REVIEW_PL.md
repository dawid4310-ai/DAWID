# Weryfikacja lokalnego wariantu GitHub Actions

29 listopada 2026 r. Podagent `limb_evidence`. Plan zapisano przed kontrolami w `PLAN_PL.md`, z uzupełnieniami przed wykonaniem dotyczącymi własnego helpera, przypiętych Actions, czytelnego statusu i trwałej rezerwacji przed HTTP.

## Wynik

**38 kontroli: PASS.** Szczegóły i hashe sprawdzonych skryptów znajdują się w `TEST_RECEIPT.json`. Kontrole wykonywano na odrębnych kopiach rzeczywistego pakietu oraz tymczasowych repozytoriach Git z lokalnym, plikowym bare remote. Nie wysłano niczego do GitHub ani żadnego innego zewnętrznego repozytorium.

Rzeczywiste zamrożone wagi wczytano w trybie `--no-network`: poprawny cykl i restart odtworzyły 18 hipotez oraz zapisaną metrykę końcowej reguły około 0,4901. Wagi pozostały niezmienione. Nie przeprowadzono treningu, nowej analizy danych biologicznych ani medycznej symulacji. Nie wykonywano helpera PubMed; w próbie offline nie był nawet wymagany w standardowej lokalizacji. Połączenia socket były blokowane w procesie kontroli i w dziecku z rzeczywistym wnioskowaniem.

Sprawdzono zachowanie terminu 2 grudnia i początku okna 24 listopada, brak resetu po restarcie mimo zmienionego testowego seeda, niepowtarzanie niezmienionej analizy, brak locków i powielonych archiwów inference w trwałym stanie, generowanie czytelnego statusu i podsumowania oraz usuwanie chwilowych dowiązań. Kontrolowana atrapa timeoutu zachowała zarezerwowany termin i kod 124. Surowy testowy tekst diagnostyczny nie trafił do publikowanego stanu.

W dwóch atrapach HTTP (`esearch`, następnie `esummary`) **przed wywołaniem transportu** niezależnie odczytano z lokalnego bare remote zapis `attempt_reserved`, przyszły termin i właściwy checkpoint. Osobna kontrola wykazała, że błąd checkpointu uniemożliwia fetch. Przed końcowym commitem zdalna rezerwacja nadal istniała, co sprawdzono jako stan odpowiadający utracie runnera przed zapisaniem odpowiedzi. Kontrole nie wysyłały prawdziwego żądania PubMed.

Końcowy zapis obejmował wyłącznie dozwolone `.evar-state`. Sprawdzono aktualizację bazowego commita po własnych zapisach, przywrócenie najnowszego stanu do starszego, oczekującego checkoutu bez zastępowania kodu oraz odmowę zapisu przy zmianie zdalnego `main` i przy niedozwolonej zmianie źródeł. Nie używano force push. Statycznie sprawdzono brak `.evar-state` w filtrze push, jedną grupę współbieżności, brak anulowania aktywnego zadania, limit 10 minut, przypięte SHA Actions, standardowy runner oraz brak cache/artifacts i aktywnego Render/vendor.

## Ograniczenia

Nie wykonano GitHub Actions, rzeczywistej autoryzacji tokenu, publikacji plików, Docker build ani wdrożenia. Nie sprawdzono sieciowo dostępności lub rozliczeń runnera; pełne SHA oficjalnych Actions przekazał koordynator po własnej weryfikacji. Wszystkie operacje Git w testach korzystały wyłącznie z lokalnych katalogów. Test nie dowodzi terminowości harmonogramu, pełnego zachowania GitHub przy awarii infrastruktury ani niezawodności usługi.

Rzeczywisty helper i późniejsze zmiany przenośnego monitora koordynator weryfikuje osobno. Wyniki tej noty dotyczą wersji zapisanych w receipt, a nie automatycznie każdej późniejszej integracji. Koordynator osobno odpowiada za rzeczywistą publikację, uprawnienia, zgodę na udostępnienie wag i odczyt pierwszego zdalnego uruchomienia. Obecność wag w lokalnym pakiecie nie oznacza ich opublikowania ani zgody na publikację.

Po zakończeniu 38 kontroli poprawiono wyłącznie docstring `actions/run_cycle.py`: opis teraz prawidłowo stwierdza, że proces potomny wykonuje checkpoint Git przed HTTP, a workflow zapisuje też stan końcowy. Kod wykonawczy nie zmienił się. Na prośbę koordynatora nie powtarzano testów dla tej zmiany tekstowej; receipt zachowuje pierwotne hashe sprawdzonych wersji i odrębne metadane korekty.

**PASS oznacza zgodność opisanej warstwy oprogramowania w ograniczonych kontrolach lokalnych.** Nie oznacza potwierdzenia przyczyny EVAR, walidacji klinicznej, przewagi sieci lub uruchomionego monitorowania w chmurze.
