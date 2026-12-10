# Pierwsze kroki

## Instalacja

Wymagania obu platform znajdziesz we [wspólnym README](../README.md#2-wymagania-sprzętowe-i-miejsce-na-dysku).

**Instalatory 0.7.2 nie mają podpisu certyfikatem wydawcy.** Instalator i aplikacja macOS mają podpis ad hoc i nie przeszły notaryzacji Apple.

### Windows x64

Gdy instalator pojawi się w sekcji Releases, pobierz z tego samego wydania plik EXE i `SHA256SUMS.txt`. W PowerShell porównaj wynik poniższego polecenia z wpisem w pliku sum kontrolnych.

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath .\Magister-Verbatim-0.7.2-Setup-x64.exe
```

Jeśli suma się różni lub źródło pliku jest niepewne, przerwij instalację. Po otwarciu pliku EXE filtr Microsoft Defender SmartScreen może wyświetlić komunikat „System Windows ochronił ten komputer”. Jeśli plik pochodzi z zaufanego źródła i suma SHA-256 się zgadza, wybierz **Więcej informacji**, sprawdź nazwę instalatora i wybierz **Uruchom mimo to**. W polu wydawcy może widnieć „Nieznany wydawca”. Jeśli system zgłasza wykrycie zagrożenia albo blokuje uruchomienie, nie oferując tej opcji, przerwij instalację. Na komputerze służbowym lub uczelnianym skontaktuj się z administratorem. [Informacje Microsoft o filtrze SmartScreen](https://learn.microsoft.com/windows/apps/package-and-deploy/smartscreen-reputation)

Przeczytaj warunki w kartach instalatora, zaznacz zgodę i wybierz „Pobierz i zainstaluj…”. Sprawdź folder, a następnie kliknij „Rozpocznij instalację”. Przy pierwszej instalacji możesz wskazać inny folder. Modele wybierzesz po instalacji. Wymagania sprzętowe opisuje [README](../README.md).

Kiedy instalator uruchomi Windows Installer (MSI), Kontrola konta użytkownika może zapytać o zgodę na wprowadzenie zmian na urządzeniu. Jeśli instalacja została rozpoczęta przez Ciebie, wybierz **Tak** lub podaj dane konta administratora, gdy system o nie poprosi. Uzupełnienie Visual C++ może otworzyć oryginalny instalator Microsoft. Jeżeli system wymaga restartu, wykonaj go przed uruchomieniem Magister Verbatim.

### macOS arm64

Pobierz instalator `-Setup.dmg` i `SHA256SUMS-macOS.txt` z tej samej paczki. Po sprawdzeniu sumy otwórz DMG i uruchom **Install Magister Verbatim**. Instalator pobierze i sprawdzi zależności, a aplikację umieści w `~/Applications`. Jeśli macOS zatrzyma pierwsze uruchomienie instalatora lub aplikacji, w instrukcji znajdziesz opis komunikatu i przycisku **Otwórz mimo to**. [Instrukcja macOS](MACOS.md#pobranie-i-instalacja)

## Modele i transkrypcja

Otwórz „Modele…”. Na pierwszy test wybierz profil CPU i lżejszy Whisper. Kreator domyślnie wybiera „Bez instalacji LLM”. Opcjonalne rozpoznawanie mówców możesz pominąć. Zapoznaj się z warunkami dostawców. Po przygotowaniu i sprawdzeniu wybranych modeli przetwarzanie działa lokalnie.

Whisper tiny i base pozwalają szybko wypróbować program, ale mogą pomijać lub zmieniać negacje, liczby i nazwy własne. Do pracy z wywiadem dobierz model do dostępnej pamięci i czasu przetwarzania. Jeśli sprzęt pozwala, porównaj większy model na krótkiej próbce z tekstem wzorcowym. Odsłuchaj każdy fragment, który zamierzasz cytować.

W karcie „Projekty” kliknij „Nowy projekt…”, wpisz nazwę i zapisz projekt. Wybierz go i kliknij „Przejdź do transkrypcji”. Dodaj nagrania, ustaw język i tryb dźwięku, a następnie wybierz „Transkrybuj oczekujące nagrania”.

Zaznacz jeden projekt i wybierz „Zmień nazwę projektu…”, aby zmienić nazwę jego folderu w katalogu danych aplikacji. Program sprawdza zajętość nazwy bez rozróżniania wielkości liter. Instrukcję otworzysz z każdej karty przyciskiem „Wyświetl instrukcję” obok „Modele…”.

Po błędzie wybierz nagranie, przeczytaj komunikat i popraw ustawienia. Kliknij „Ponów transkrypcję”, aby zapisać nową próbę. Wcześniejsze wyniki będą dostępne w karcie „Projekty”.

## Aktualizacja i ponowna instalacja 0.7.2

Zamknij program i uruchom instalator 0.7.2 dla swojego systemu. Na Windows potwierdź dotychczasowy folder programu. Na macOS instalator umieszcza aplikację w `~/Applications`. Po aktualizacji sprawdź konfigurację w oknie „Modele…”.

Wcześniejsze wyniki otworzysz przez „Otwórz zapisany wynik…”. Jeśli kolejki nie można wznowić, program może zaproponować rozpoczęcie nowej próby.

## Kontrola

Odsłuchuj wypowiedzi i porównuj je z tekstem. Lista „Prędkość odtwarzania” pozwala wybrać tempo od 0,5× do 2×. Zmień podpisy dwóch rozmówców w całym otwartym wyniku przez „Zmień nazwy rozmówców…”. Gdy sprawdzisz fragment z nagraniem, kliknij „Potwierdź odsłuch i przejdź dalej”.

„Pokaż zmiany” pozwala nadal edytować tekst. LLM ma czerwone usunięcia i zielone wstawienia, a własne zmiany — jasnoniebieskie oznaczenia. Własna poprawka ma pierwszeństwo w swoim zakresie. Wybór propozycji wyróżnia ją w tekście; „Następna sugestia” przechodzi do kolejnej propozycji bieżącej wypowiedzi.

„Pomiń w eksporcie” pomija widoczny fragment w dokumencie Word. Aby go przywrócić, wybierz „Uwzględnij w eksporcie”. W ustawieniach kontroli określisz, czy pracujesz na całych wypowiedziach, czy na krótszych odcinkach.

Przy podpisie „Rozmówca nieustalony” kliknij „Przypisz mówcę…”. Wybierz osobę z listy lub wpisz nową nazwę. Przypisanie obejmuje tę wypowiedź w bieżącym wariancie i pojawi się w dokumencie Word. Możesz je zmienić lub przywrócić oznaczenie automatyczne.

## Eksport i dane

Nazwa pliku nagrania może trafić do widocznego tytułu dokumentu Word oraz jego metadanych. Do eksportów przeznaczonych do udostępnienia używaj nazw kodowych nagrań, np. `W07_2026-11`, i sprawdź tytuł gotowego dokumentu.

W karcie „Eksport” wybierz „Zapisz dokument Word…”, aby zapisać tekst po kontroli. Dokument można zapisać przy pełnym, częściowym lub zerowym potwierdzeniu odsłuchu. Pod podpisem mówcy znajduje się zakres czasu całej wypowiedzi i informacja o odsłuchu. Wyniki automatyczne i panel HTML odtworzysz z menu „Więcej opcji eksportu”.

„Eksportuj dane projektu…” zapisuje ustawienia, błędy i dostępne wyniki modeli w ZIP-ie bez audio. Funkcja działa również po nieudanej próbie. Pakiet może zawierać tekst rozmowy. Przed udostępnieniem sprawdź zawartość i [opis prywatności](PRIVACY.md).

## Usunięcie programu

Na Windows uruchom EXE i wybierz „Odinstaluj” lub skorzystaj z wpisu aplikacji w ustawieniach systemowych. Domyślnie usuwany jest program. Usunięcie modeli, danych i wskazanych projektów wymaga osobnego wyboru i jest trwałe. Anulowanie wyboru pozostawia aplikację zainstalowaną.

Na macOS zamknij program i przenieś aplikację do Kosza. Modele, dane i wyniki pozostają na dysku. [Pomoc i diagnostyka](../SUPPORT.md)
