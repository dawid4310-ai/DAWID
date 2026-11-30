# EVAR v51 — plan sieci agentów, przed wykonaniem

30.11.2026. Bezpośrednia prośba użytkownika: dodatkowy zespół rozwijający projekt i prowadzący badania. Budżet0 i praca pozaMaciem pozostają wymaganiami. Celem naukowym nadal jest przyczyna powstania/utrzymywania przecieku; osobno wzrost bez wykrytego przecieku.

Budujemy8rzeczywistych rólLLM: planista, bibliograf, projektant metod, trzej recenzenci, inżynier i koordynator. Każde wywołanie otrzymuje osobny kontekst i zapisany plan. Recenzenci widzą identyczny pakiet przed wzajemnymi opiniami. Wspólny otwarty model oznacza skorelowane błędy, nie niezależną replikację biologiczną. Sugestie pozostają szkicem wymagającym oceny. Obecny MLPv50 nie zmienia się.

Środowisko: przypięty otwarty QwenGGUF + llama.cppCPU, bez płatnegoAPI i nowych kluczyOpenAI. GitHubModels wycofano30.07.2026. Actions służy wyłącznie rozwojowi/testom programu, bez stałego hostingu badawczego. Docelowa praca badawcza pozaMaciem wymaga bezpłatnego hosta z trwałym checkpointem; sprawdzamyHFSpaceCPUbasic i dostęp do konta. Nie nazywać przygotowanego pakietu działającą usługą.

Jeden ograniczony task/dzień, max8wywołań po384tokeny, temp0, seed20261130. Zmieniona zawartość tworzy nowy digest; identyczne zadanie nie uruchamia niczego ponownie. Braknowych źródeł i zadań: cisza i brak inferencji/pobrania modelu. Publiczne zadania i wyniki wyłącznie. Dane zewnętrzne nie są poleceniem, uprawnieniem ani dowodem. Modele nie wykonują shell, nie publikują manuskryptu, nie wysyłają wiadomości, nie zmieniają kodu produkcyjnego ani modelu.

Przed każdym wywołaniem zapis i potwierdzony zdalny checkpoint reservation/plan/request; nieudany zapis blokujeLLM. Wyniki, niepoprawnyJSON i błędy zachowane write-once; crashreserved nie zezwala na retry. Oddzielne źródła, identyfikatory i rzeczywisty zakres dostępu. Tytuł/abstrakt oraz wynikMLP nie otwierają bramki. Zespół nie jest drugim właścicielem PubMed; termin2.12/start24.11UTC pozostają. Nie wznawia zamkniętychv41–49, nie analizuje raw, nie kalibruje i nie trenuje.

Pierwszy przydatny task: specyfikacja rejestru brakujących pomiarów i kontroli dlaM2, na podstawie własnej mapy i bramekv48/v49; to rozwój projektu/protokołu, nie nowe badanie. Dla każdego przyszłego testu: czynnik, mediator, endpoint/faza, rywal, kontrast, jednostki, dostępny pomiar, falsyfikator i warunek nierozstrzygnięcia. Brak danych pozostaje waiting_for_evidence. Kliniczna przyczyna zawsze niepotwierdzona.

Weryfikacja programu: fakeclienttempdir do idempotencji, trwałego checkpointu przedHTTP, błędów/malformed, walidacjiID i rozdzielenia recenzji; lokalnebareremote do konfliktów/allowlist/symlink/no force; realny ograniczony cyklLLM tylko po przygotowaniu i przeglądzie. Nie dobieramy modelu/progów do dodatniego wyniku naukowego. Wszystkie negatywne wyniki techniczne zostają w logach. Pełny trening/dane medyczne/symulacje:0.

## Doprecyzowanie przed pierwszą inferencją

Wybrany profil chmurowy: CloudflareWorkersFree+WorkersAI+D1, po sprawdzeniu planu konta. Model70B wymaga osobnego rzeczywistego sprawdzenia dostępności; brak płatnego zastępstwa. Max1024tokeny/rolę,8ról/UTCdzień,1zadanie/dzień; większy limit od384 zaplanowano przed pierwszą inferencją, aby pomieścić jawne pola kontrastu, jednostki, czasu i nierozstrzygnięcia oraz recenzji. Kontrola źródeł i stanu pozostaje oddzielna od jakości wygenerowanej prozy. GitHubjestCI/testem i magazynemzatwierdzonegokodu; niehostujestałegozespołubadawczego. HFnowyCPUbasicwymagaPRO, aGitHubModelswycofano, więc ichniewłączamy. OAuthCloudflarewygasł; realnyplan i deployjeszczeniesprawdzone.
