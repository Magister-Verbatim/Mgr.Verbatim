# Pomoc i diagnostyka

Instrukcja zgłaszania uwag i błędów jest w [README](README.md#14-zgłoszenia). Luki bezpieczeństwa i sprawy poufne zgłaszaj e-mailem na mgr.verbatim@pm.me, używając przykładów syntetycznych.

## Dzienniki i wersja instalatora

Logi instalatora Windows są w `%LOCALAPPDATA%\MagisterVerbatimSetup\logs`. Przy nieudanej instalacji część logów pozostaje też w katalogu roboczym wskazanym przez komunikat. Wersja instalatora Windows jest zapisana we właściwościach EXE, np. `0.7.2+setup.20261210.1`. Jeśli na Macu problem pojawia się przed otwarciem aplikacji, zapisz komunikat Findera lub systemu.

## Częste sytuacje

**Instalacja na Windows długo stoi na jednym procencie.** Łączny procent jest orientacyjny. Największe pobrania, budowa aplikacji i kompresja mogą aktualizować postęp skokowo. Sprawdź opis etapu i aktywność dziennika.

**Mało miejsca.** Na Windows zarezerwuj 40 GB na czas instalacji. Na macOS uwzględnij DMG, pobrania tymczasowe i aplikację instalowaną w katalogu użytkownika. Na obu platformach dodatkowe miejsce zajmują modele, nagrania i wyniki. [Wymagania](README.md#2-wymagania-sprzętowe-i-miejsce-na-dysku)

**Brak modeli lub dostępu do Community-1.** Przygotuj wybrane modele w „Modele…”. Model bramkowany wymaga osobnej akceptacji dostawcy i tokena odczytu. Możesz zacząć bez rozpoznawania mówców i bez LLM. Nigdy nie wklejaj tokena do Issues.

**Odinstalowanie.** Na Windows użyj „Odinstaluj” w EXE i sprawdź zakres usuwania. Na macOS zamknij aplikację i przenieś ją do Kosza. W obu przypadkach dane użytkownika można zachować. [Instrukcja użytkownika](docs/USER_GUIDE.md#usunięcie-programu)

**Zapora Windows zatrzymuje przetwarzanie.** Aplikacja potrzebuje włączonej Zapory Windows we wszystkich profilach oraz reguł dodawanych przez instalator. Jeśli inny program ochronny wyłącza któryś profil, skontaktuj się z administratorem. Przy brakujących regułach użyj naprawy instalacji. Jeśli program nie może odczytać stanu zapory, sprawdź dostępność usługi z administratorem.

**Transkrypcja się nie powiodła.** Wybierz nagranie w „Transkrypcji” i przeczytaj wskazówkę pod listą. Po poprawieniu ustawień kliknij „Ponów transkrypcję”.

**Wynik jest błędny.** Odsłuchaj nagranie i popraw tekst w „Kontroli”. Opcja „Pomiń w eksporcie” pomija fragment w dokumencie. Nagranie źródłowe i dane wyniku pozostają w projekcie.

**Potrzebne są dane do analizy wyniku.** Użyj „Eksportuj dane projektu…” w karcie „Eksport”. ZIP może zawierać tekst rozmowy, wyniki modeli i metadane. Do zgłoszeń dołączaj pakiety z nagrań syntetycznych. „Zapisz raport techniczny (JSON)…” w menu „Więcej opcji eksportu” pozwala zapisać osobny raport pomijający tekst rozmowy.
