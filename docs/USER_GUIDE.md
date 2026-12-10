# Pierwsze kroki

## Instalacja

1. Sprawdź [wymagania sprzętowe](../README.md#2-wymagania-sprzętowe-i-miejsce-na-dysku). Na Windows potrzebujesz systemu 10 lub 11 x64 i procesora z AVX2. Na Macu potrzebujesz Apple Silicon (M1 lub nowszy) i co najmniej macOS 14 Sonoma.
2. Na [stronie wydania 0.7.2](https://github.com/Magister-Verbatim/Mgr.Verbatim/releases/tag/v0.7.2) rozwiń **Assets**. Na Windows pobierz `Magister-Verbatim-0.7.2-Setup-x64.exe` i `SHA256SUMS.txt`. Na Macu pobierz `Magister-Verbatim-0.7.2-macOS-arm64-Setup.dmg` i `SHA256SUMS-macOS.txt`.
3. Oblicz i porównaj sumę kontrolną według instrukcji dla swojego systemu. Jeśli wartości są różne, pobierz plik ponownie ze strony wydania. Na Windows uruchom EXE i potwierdź instalację jako administrator. Na Macu otwórz DMG, wybierz **Install Magister Verbatim** i zostaw obraz otwarty do końca instalacji. [Sprawdzenie sumy i instalacja na Windows](../README.md#windows-x64--instalator-exe) · [Sprawdzenie sumy i instalacja na macOS](MACOS.md#pobranie-i-instalacja)

Instalatory mogą wywołać ostrzeżenie systemu o reputacji pliku lub weryfikacji wydawcy. Jeśli system zgłasza zagrożenie lub uszkodzenie pliku, przerwij instalację. Przy blokadzie na zarządzanym komputerze skontaktuj się z administratorem. [Pomoc przy instalacji](../SUPPORT.md#problem-z-instalacją)

## Modele i transkrypcja

Na początek wystarczy jeden model rozpoznawania mowy. Możesz użyć [syntetycznego nagrania testowego](https://github.com/Magister-Verbatim/Mgr.Verbatim/blob/v0.7.2/fixtures/publication.wav). Na GitHubie otwórz plik i wybierz **Download raw file**.

1. W aplikacji kliknij „Modele…”. Wybierz profil procesora, zaznacz „Pokaż więcej modeli rozpoznawania mowy” i wybierz **Whisper tiny**. Pozostaw „Bez instalacji LLM” i odznacz „Pobierz Community-1 do rozpoznawania mówców”. Kliknij „Przygotuj i sprawdź modele”. Po zakończeniu możesz pracować offline.
2. W karcie „Projekty” kliknij „Nowy projekt…”, wpisz nazwę i zapisz projekt. Wybierz „Przejdź do transkrypcji”, dodaj nagranie oraz sprawdź język i tryb dźwięku. Kliknij „Transkrybuj oczekujące nagrania”.
3. Wybierz gotowy wynik i kliknij „Otwórz w Kontroli”. Odsłuchaj wypowiedzi i popraw tekst. Po sprawdzeniu fragmentu możesz użyć „Potwierdź odsłuch i przejdź dalej”.
4. Kliknij „Przejdź do eksportu” i wybierz „Zapisz dokument Word…”. Po zapisaniu otwórz dokument, sprawdź podpisy mówiących i zakres tekstu porównanego z nagraniem. Jeżeli dokument ma trafić do innej osoby, sprawdź też jego tytuł i metadane.

Whisper tiny szybko pozwala wypróbować program, ale może pomijać lub zmieniać negacje, liczby i nazwy własne. Przed cytowaniem odsłuchaj każdy wybrany fragment. Dobierz model do sprzętu i porównaj jego wyniki na krótkiej próbce. [Wybór modeli](../README.md#4-modele-i-konfiguracja-programu)

Jeśli transkrypcja się nie powiedzie, wybierz nagranie i przeczytaj komunikat. Po poprawieniu ustawień kliknij „Ponów transkrypcję”. Nowa próba zachowa wcześniejsze wyniki w „Projektach”. Pomoc otworzysz z każdej karty przyciskiem „Wyświetl instrukcję”.

„Zmień nazwę projektu…” zmienia nazwę projektu i jego folderu w katalogu danych aplikacji. Nagrania i zapisane wyniki pozostają w dotychczasowych miejscach.

## Aktualizacja i ponowna instalacja 0.7.2

Zamknij program i zrób kopię ważnych projektów. Uruchom instalator 0.7.2 dla swojego systemu. Na Windows potwierdź dotychczasowy folder programu. Na macOS instalator umieszcza aplikację w `~/Applications`. Po aktualizacji sprawdź konfigurację w „Modele…”.

Wcześniejsze wyniki otworzysz przez „Otwórz zapisany wynik…”. Jeśli kolejki nie można wznowić, program może zaproponować rozpoczęcie nowej próby.

## Kontrola

Odsłuchuj wypowiedzi i porównuj je z tekstem. Lista „Prędkość odtwarzania” pozwala wybrać tempo od 0,5× do 2×. Zmień podpisy dwóch rozmówców w całym otwartym wyniku przez „Zmień nazwy rozmówców…”. Gdy sprawdzisz fragment z nagraniem, kliknij „Potwierdź odsłuch i przejdź dalej”.

„Pokaż zmiany” pozwala nadal edytować tekst. LLM ma czerwone usunięcia i zielone wstawienia, a własne zmiany — jasnoniebieskie oznaczenia. Własna poprawka ma pierwszeństwo w swoim zakresie. Wybór propozycji wyróżnia ją w tekście; „Następna sugestia” przechodzi do kolejnej propozycji bieżącej wypowiedzi.

„Pomiń w eksporcie” pomija widoczny fragment w dokumencie Word. Aby go przywrócić, wybierz „Uwzględnij w eksporcie”. W ustawieniach kontroli określisz, czy pracujesz na całych wypowiedziach, czy na krótszych odcinkach.

Przy podpisie „Rozmówca nieustalony” kliknij „Przypisz mówcę…”. Wybierz osobę z listy lub wpisz nową nazwę. Przypisanie obejmuje tę wypowiedź w bieżącym wariancie i pojawi się w dokumencie Word. Możesz je zmienić lub przywrócić oznaczenie automatyczne.

## Eksport i dane

Nazwa pliku nagrania może trafić do widocznego tytułu dokumentu Word oraz jego metadanych. Do eksportów przeznaczonych do udostępnienia używaj nazw kodowych nagrań, np. `W07_2026-11`, i sprawdź tytuł gotowego dokumentu.

W karcie „Eksport” wybierz „Zapisz dokument Word…”, aby zapisać tekst po kontroli. Dokument można zapisać przy pełnym, częściowym lub zerowym potwierdzeniu odsłuchu. Pod podpisem mówcy znajduje się zakres czasu całej wypowiedzi i informacja o odsłuchu. Wyniki automatyczne i panel HTML odtworzysz z menu „Więcej opcji eksportu”.

Jeśli zgłaszasz błąd, zacznij od „Więcej opcji eksportu” → „Zapisz raport techniczny (JSON)…”. Przejrzyj plik przed wysłaniem. „Eksportuj dane projektu…” zapisuje ZIP z ustawieniami, błędami i wynikami modeli. ZIP nie zawiera audio, ale może zawierać tekst rozmowy. Do zgłoszenia używaj ZIP-u wyłącznie z syntetycznego projektu. [Pomoc](../SUPPORT.md#problem-w-działającej-aplikacji) · [Prywatność i dane projektu](PRIVACY.md)

## Usunięcie programu

Na Windows uruchom EXE i wybierz „Odinstaluj” lub skorzystaj z wpisu aplikacji w ustawieniach systemowych. Domyślnie usuwany jest program. Usunięcie modeli, danych i wskazanych projektów wymaga osobnego wyboru i jest trwałe. Anulowanie wyboru pozostawia aplikację zainstalowaną.

Na macOS zamknij program i przenieś aplikację do Kosza. Modele, dane i wyniki pozostają na dysku. [Pomoc i diagnostyka](../SUPPORT.md)
