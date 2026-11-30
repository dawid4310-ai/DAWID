# EVAR — zespół agentów badawczych

[Panel zespołu](https://evar-agent-network.evar-agent-network-worker.workers.dev/) działa w osobnym obszarze Cloudflare Free, także przy wyłączonym Macu. Pierwszy cykl obejmował osiem rzeczywistych wywołań i zapisów. Audyt techniczny przeszedł; ocena merytoryczna nie przyjęła szkicu M2 jako gotowej specyfikacji. Pierwszy automatyczny przebieg wykrył błąd zgodności pobierania kolejki. Naprawę sprawdzono na aktywnej produkcji; faktyczny stan harmonogramu pokazuje osobny zapis last_automatic_check. Szczegóły: REPORT_PL.md i deployment.json.

Zespół rozwija projekt badawczy: porządkuje dostarczone publiczne materiały, planuje pomiary, krytykuje wnioski i proponuje poprawki programu. Nadal nie ustalono przyczyny klinicznej przecieków.

## Role i przepływ

| Agent | Zadanie |
|---|---|
| Planista | Jedno ograniczone pytanie, cel i warunek zatrzymania. |
| Bibliograf | Tożsamość i zakres dostępu do dostarczonych źródeł. |
| Projektant metod | Czynnik, mediator, kontrast, jednostki, pomiar i falsyfikator. |
| Recenzent przyczynowości | Rywale, chronologia i identyfikacja mediatora. |
| Recenzent ekspozycji | Stężenia, czas, kontrole, żywotność i brakujące dane. |
| Recenzent przenoszenia | Granica między modelem komórkowym a drogą krwi i EVAR. |
| Inżynier | Konkretna propozycja poprawki programu i jej sprawdzenia. |
| Koordynator | Zestawienie sporów, braków i następnego uzasadnionego zadania. |

```mermaid
flowchart LR
 P[Planista] --> B[Bibliograf]
 P --> M[Projektant metod]
 B --> M
 M --> R1[Przyczynowość]
 M --> R2[Ekspozycja]
 M --> R3[Przenoszenie do EVAR]
 M --> D[Inżynier]
 R1 --> K[Koordynator]
 R2 --> K
 R3 --> K
 D --> K
 K --> Q[Kolejka projektu i ocena]
```

Trzy recenzje mają ten sam zamrożony materiał i oddzielne konteksty. Wspólny model może popełniać wspólne błędy; zgodność agentów nie jest replikacją biologiczną. Wynik pozostaje szkicem, a zamknięte bramki danych nie otwierają się przez głosowanie.

## Co uruchamia pracę

Nowe zatwierdzone zadanie lub rzeczywista zmiana bibliograficznej kolejki z jednego istniejącego monitora. Identyczna zawartość nie uruchamia ponownej analizy. Zegar tylko sprawdza, czy jest nowe zadanie. Pierwsze zadanie dotyczy rejestru brakujących pomiarów M2; to specyfikacja programu i przyszłego badania, nie wykonane doświadczenie.

Bramki v48/v49, wyniki null/przeciwne i niepełny indeks duplikatów pozostają. Tytuł/abstrakt oraz sugestia MLP nie identyfikują mechanizmu. Nie wykonujemy drugiej kwerendy PubMed, nowych symulacji medycznych, treningu lub reanalizy raw. Konkretny nowy plik pomiarów wymaga osobnego planu i sprawdzenia zakresu dostępu.

## Trwałość i budżet

Docelowy profil: Cloudflare Workers Free, Workers AI i D1. Najwyżej jedno nowe zadanie i osiem wywołań na dzień UTC, maksymalnie1024tokeny na rolę; przy braku zadania nie ma inferencji. Rezerwacja zadania i plan są zapisywane przed wywołaniem. Błąd, przerwanie lub brak limitu dają jawny status wymagający oceny, bez automatycznego ponowienia lub płatnego zastępstwa. Sprawdzamy plan konta przed wdrożeniem; brak potwierdzenia Free blokuje uruchomienie.

Model produkcyjny ma osobno zapisany identyfikator. Zamrożony MLPv50 pozostaje klasyfikatorem tytułów; nowi agenci LLM są odrębnym komponentem. Opinie i propozycje kodu są danymi do kontroli, nie poleceniami do wykonania. Zespół nie zmienia automatycznie produkcyjnego kodu, uprawnień, modelu, równań lub dat monitora. Sprawdzone propozycje techniczne może realizować koordynator projektu w osobnym przebiegu z adekwatną weryfikacją.

GitHub służy przechowywaniu zatwierdzonego kodu i testowaniu. CPU/Qwen oraz Githelper pozostają opcją rozwojową z testami; nie są aktywnym hostem zespołu badawczego. Nowy HFCPUbasic wymaga płatnego planu; GitHubModels zostało wycofane. Nie używamy tych wariantów jako bezpłatnej usługi.

Aktualny stan, rzeczywiste wywołania i adres panelu zapisuje deployment.json. Sam kod, test z atrapą lub gotowa konfiguracja nie potwierdzają działania poza Maciem.
