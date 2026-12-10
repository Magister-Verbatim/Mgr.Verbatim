# Pomoc i zgłaszanie błędów

Jeżeli coś nie działa tak, jak oczekujesz, podaj wersję Magister Verbatim, wersję systemu, kroki odtworzenia oraz treść komunikatu. Napisz, jaki wynik otrzymujesz i jakiego się spodziewasz. Uwagi i błędy możesz zgłaszać w publicznej sekcji [Issues](https://github.com/Magister-Verbatim/Mgr.Verbatim/issues). W sprawie poufnej albo dotyczącej luki bezpieczeństwa napisz na [mgr.verbatim@pm.me](mailto:mgr.verbatim@pm.me).

Do odtworzenia problemu użyj nagrania syntetycznego. Przed wysłaniem raportu, zrzutu ekranu lub fragmentu dziennika usuń dane osobowe, nazwy kont, prywatne ścieżki i tokeny. Rzeczywiste nagrania, transkrypcje i projekty zachowaj u siebie. [Prywatność i dane projektu](docs/PRIVACY.md)

## Problem w działającej aplikacji

1. Jeśli problem dotyczy nagrania, zaznacz je w „Transkrypcji” i przeczytaj komunikat pod listą. Przy problemie z modelem otwórz „Modele…” i sprawdź konfigurację.
2. W karcie „Eksport” otwórz „Więcej opcji eksportu” i wybierz „Zapisz raport techniczny (JSON)…”. Raport może zawierać wersję aplikacji, informacje o sprzęcie, stan etapów i kody błędów. Program nie dodaje do raportu tekstu wywiadu ani ścieżki do nagrania. Przejrzyj plik przed wysłaniem.
3. Jeżeli potrzebny jest pełniejszy przykład, odtwórz problem na syntetycznym projekcie. Dopiero wtedy użyj „Eksportuj dane projektu…”. Archiwum ZIP może zawierać tekst transkrypcji, nazwy nagrań, metadane i tekst przekazany modelowi językowemu.

Jeśli w transkrypcji pojawiają się błędne słowa lub podpisy rozmówców, odsłuchaj nagranie i popraw tekst w „Kontroli”. „Pomiń w eksporcie” usuwa fragment z dokumentu po kontroli. Nagranie źródłowe i dane wyniku pozostają w projekcie. [Instrukcja kontroli i eksportu](docs/USER_GUIDE.md#kontrola)

## Problem z instalacją

- **Windows.** Przepisz komunikat i podaj wersję instalatora z właściwości pliku EXE, np. `0.7.2+setup.20261210.1`. Jeśli instalator się otwiera, użyj „Otwórz dzienniki instalatora”. Dzienniki znajdują się w `%LOCALAPPDATA%\MagisterVerbatimSetup\logs` lub w katalogu roboczym wskazanym w komunikacie.
- **macOS.** Zapisz treść komunikatu z Findera lub instalatora i godzinę próby. Jeśli okno błędu udostępnia „Pokaż dziennik”, użyj tego przycisku. Dzienniki instalacji znajdują się w `~/Library/Logs/MagisterVerbatim`. [Dzienniki i diagnostyka macOS](docs/MACOS.md#próba-na-fizycznym-macu-i-zbieranie-dzienników)

Jeżeli Windows długo pokazuje tę samą wartość procentową, sprawdź opis bieżącego etapu. Pobieranie bibliotek, budowa aplikacji lub kompresja mogą aktualizować postęp skokowo. Na czas instalacji Windows warto zarezerwować około 40 GB wolnego miejsca. Modele, nagrania i wyniki wymagają dodatkowej przestrzeni. [Wymagania sprzętowe](README.md#2-wymagania-sprzętowe-i-miejsce-na-dysku)

### Ostrzeżenie SmartScreen na Windows

Jeżeli SmartScreen pokazuje komunikat „System Windows ochronił ten komputer”, najpierw sprawdź, czy EXE pochodzi ze strony wydania i czy jego suma zgadza się z `SHA256SUMS.txt`. Wybierz **Więcej informacji** i sprawdź nazwę pliku. System może pokazać „Nieznany wydawca”. Jeżeli źródło i suma się zgadzają, a system udostępnia **Uruchom mimo to**, możesz skorzystać z tej opcji. Gdy system wykryje zagrożenie albo administrator blokuje instalację, przerwij próbę. [Informacje Microsoft o filtrze SmartScreen](https://learn.microsoft.com/windows/apps/package-and-deploy/smartscreen-reputation)

## Brak dostępu do modelu lub problem z zaporą

- **Community-1.** Pobranie modelu do rozróżniania osób mówiących wymaga zaakceptowania warunków dostawcy i tokena odczytu. Do pierwszej transkrypcji możesz użyć modelu rozpoznawania mowy i pominąć zarówno Community-1, jak i automatyczną redakcję. Token zachowaj u siebie.
- **Zapora Windows.** Zainstalowana aplikacja korzysta z reguł Zapory Windows i wymaga włączonej zapory we wszystkich profilach. Przy braku reguł użyj naprawy instalacji. W przypadku konfliktu z innym programem ochronnym lub blokady na komputerze służbowym skontaktuj się z administratorem.

## Odinstalowanie

Na Windows użyj „Odinstaluj” w instalatorze EXE i sprawdź zakres usuwania. Domyślne odinstalowanie zachowuje modele, dane i projekty. Na macOS przeniesienie aplikacji do Kosza pozostawia katalog danych i wyniki na dysku. [Usunięcie programu i danych](docs/USER_GUIDE.md#usunięcie-programu)
