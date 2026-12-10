# Magister Verbatim 0.7.2

*on the record, off the cloud*

[English documentation](README.en.md)

**Oprogramowanie do lokalnej transkrypcji wywiadów w badaniach jakościowych**

- **Autor:** Piotr Lewulis, Katedra Kryminalistyki, Wydział Prawa i Administracji Uniwersytetu Warszawskiego
- **System:** Windows 10/11 (x64) · macOS 14 lub nowszy (Apple Silicon)
- **Język interfejsu:** polski
- **Licencja kodu własnego:** MIT

**Wydanie przedpremierowe do testów funkcjonalnych.** [Pobierz Magister Verbatim 0.7.2](https://github.com/Magister-Verbatim/Mgr.Verbatim/releases/tag/v0.7.2) · [Instalacja na Windows i macOS](#3-instalacja-i-ponowna-instalacja) · [Pierwsza transkrypcja](#5-pierwsza-transkrypcja-w-pięciu-krokach) · [Pomoc i zgłoszenia](#14-zgłoszenia)

[Wymagania sprzętowe](#2-wymagania-sprzętowe-i-miejsce-na-dysku) · [Zmiany w 0.7.2](RELEASE_NOTES.md)

## 1. O PROGRAMIE

Magister Verbatim powstał z myślą o osobach prowadzących badania jakościowe, które potrzebują bezpłatnego, lokalnego narzędzia do transkrypcji indywidualnych wywiadów pogłębionych (IDI), a następnie do samodzielnej weryfikacji i redakcji tekstu.

Program przekształca nagranie mowy w tekst za pomocą modeli automatycznego rozpoznawania mowy (ASR, ang. *Automatic Speech Recognition*). Opcjonalnie rozróżnia głosy rozmówców (diaryzacja) i proponuje zmiany w tekście za pomocą dużych modeli językowych (LLM, ang. *Large Language Models*). W zakładce „Kontrola” można odsłuchać kolejne fragmenty nagrania i wprowadzić własne poprawki, a następnie wyeksportować gotowy tekst do edytowalnego pliku DOCX.

Nie trzeba korzystać ze wszystkich tych funkcji. Można ograniczyć się do automatycznej transkrypcji, samodzielnej korekty tekstu i eksportu dokumentu, bez instalowania modeli służących do jego redakcji czy automatycznego rozróżniania głosów.

Magister Verbatim uruchamia modele lokalnie, na komputerze użytkownika. Po zainstalowaniu programu i pobraniu wybranych modeli transkrypcja, kontrola oraz redakcja działają offline. Program podczas tych czynności nie przesyła nagrań ani treści wywiadów do zewnętrznych usługodawców. Podczas pobierania dostawcy mogą otrzymywać dane połączenia i uwierzytelnienia. [Prywatność i warunki korzystania z modeli](#11-prywatność-i-warunki-korzystania-z-modeli)

Jakość transkrypcji zależy od nagrania i wybranego modelu ASR. Większy model może lepiej rozpoznawać mowę, ale wymaga więcej pamięci i nie gwarantuje lepszego wyniku dla danego nagrania. Modele mogą błędnie rozpoznawać słowa, pomijać fragmenty, mylić rozmówców lub proponować zmiany sensu wypowiedzi. Przed wykorzystaniem transkrypcji w badaniach zawsze porównaj ją z nagraniem źródłowym. [Wybór modeli](#4-modele-i-konfiguracja-programu)

Program zaprojektowano przede wszystkim do polskojęzycznych rozmów dwuosobowych między osobą prowadzącą wywiad a rozmówcą. Automatyczna diaryzacja rozróżnia dwóch mówców. Transkrypcja po angielsku jest dostępna eksperymentalnie z modelami Whisper. Interfejs i automatyczna redakcja tekstu są przeznaczone do pracy po polsku.

Zawsze zachowuj niezależne kopie oryginalnych nagrań i ważnych wyników pracy.

Jeśli używasz Magister Verbatim w badaniach, podaj w publikacji numer użytej wersji. [Sugerowany format cytowania](#sugerowany-format-cytowania-wersji-072)

## 2. WYMAGANIA SPRZĘTOWE I MIEJSCE NA DYSKU

| Wymaganie | Windows | macOS |
| --- | --- | --- |
| System | Windows 10 lub 11 w wersji 64-bitowej | macOS 14 Sonoma lub nowszy |
| Procesor | x64 z obsługą AVX2 | Apple Silicon (M1 lub nowszy) |
| Miejsce na czas instalacji | Około 40 GB na pobrane pliki, pliki tymczasowe i program | Miejsce na obraz DMG, pobrane pliki, pliki tymczasowe i program |

Na obu systemach 8 GB RAM stanowi racjonalną granicę wymagań minimalnych. W takiej konfiguracji można spróbować uruchomić transkrypcję modelem Whisper tiny bez automatycznej redakcji. Powodzenie zależy od ilości rzeczywiście wolnej pamięci.

Na Windows zaleca się 16 GB RAM na początek, a przy rozbudowanej konfiguracji co najmniej 32 GB RAM.

Zarezerwuj osobne miejsce na modele, nagrania, wyniki i eksporty. Whisper tiny zajmuje około 78 MB. Większe modele mogą zajmować kilka lub kilkanaście GB. Rozmiary pobrań i szacunkowe wymagania wybranego zestawu pokazuje okno „Modele…”.

### Opcjonalne przyspieszenie obliczeń

| Zadanie | Windows | macOS |
| --- | --- | --- |
| Rozpoznawanie mowy | Procesor lub, w obsługiwanej konfiguracji, karta NVIDIA z CUDA | Procesor |
| Redakcja tekstu przez model językowy | Procesor lub karta NVIDIA z CUDA | Procesor lub karta graficzna Apple w trybie Metal |

Na Macu rozróżnianie rozmówców również działa na procesorze. Na Windows pełny profil GPU z redakcją LLM wymaga sterownika obsługującego CUDA 13.4. Przy większych modelach zaleca się około 16 GB pamięci karty graficznej (VRAM) lub więcej. Na Macu procesor i karta graficzna współdzielą pamięć, więc dostępny zapas zależy od otwartych aplikacji i wybranego modelu.

## 3. INSTALACJA I PONOWNA INSTALACJA

W [wydaniu 0.7.2](https://github.com/Magister-Verbatim/Mgr.Verbatim/releases/tag/v0.7.2) rozwiń **Assets** (pliki do pobrania). Pobierz instalator i jego plik z sumami SHA-256 z tego samego wydania. Suma kontrolna to ciąg znaków, który pozwala sprawdzić, czy pobrany plik jest identyczny z udostępnionym. Jeśli suma się różni, przerwij instalację i pobierz plik ponownie ze strony wydania.

W obu systemach potrzebujesz połączenia z Internetem do instalacji i pierwszego pobrania modeli. Potem możesz transkrybować, poprawiać tekst i eksportować dokumenty offline.

Instalator Windows jest udostępniany bez podpisu certyfikatem wydawcy. Instalator i aplikacja macOS mają podpis ad hoc i nie przeszły notaryzacji Apple. Jeśli system zgłasza zagrożenie lub uszkodzenie pliku, przerwij instalację. Przy blokadzie na sprzęcie służbowym lub uczelnianym skontaktuj się z administratorem.

### Windows x64 — instalator EXE

1. **Pobierz pliki.** Wybierz `Magister-Verbatim-0.7.2-Setup-x64.exe` i `SHA256SUMS.txt`.
2. **Sprawdź sumę.** W Eksploratorze plików otwórz folder z pobranymi plikami. W pasku adresu wpisz `powershell` i naciśnij Enter. Uruchom polecenie i porównaj wynik z wierszem zawierającym nazwę EXE w pliku `SHA256SUMS.txt`.

   ```powershell
   Get-FileHash -Algorithm SHA256 -LiteralPath .\Magister-Verbatim-0.7.2-Setup-x64.exe
   ```

3. **Uruchom instalator.** Otwórz EXE. Jeżeli Windows wyświetli ostrzeżenie o reputacji pliku („System Windows ochronił ten komputer”), postępuj zgodnie z [instrukcją dotyczącą SmartScreen](SUPPORT.md#ostrzeżenie-smartscreen-na-windows).
4. **Zainstaluj program.** Przeczytaj warunki, zaznacz zgodę i kliknij „Pobierz i zainstaluj…”. Sprawdź folder programu i wybierz tryb obliczeń. Do pierwszej próby wybierz „Tylko CPU”. Kliknij „Rozpocznij instalację”. Jeśli potwierdzenia zażąda Kontrola konta użytkownika, udziel zgody lub podaj dane administratora. Instalator może również uruchomić instalator Microsoft Visual C++.
5. **Otwórz program.** Wybierz „Uruchom Magister Verbatim”. Jeśli system poprosi o ponowne uruchomienie, zrestartuj komputer. W aplikacji kliknij „Modele…” i przejdź do [pierwszej transkrypcji](#5-pierwsza-transkrypcja-w-pięciu-krokach). Instrukcję znajdziesz także w menu Start pod „README i instrukcja”.

Tryb „Automatycznie (CUDA lub CPU)” kończy instalację w trybie CPU po nieudanym pobraniu CUDA. Tryb „GPU (wymaga CUDA)” zatrzymuje instalację i podaje przyczynę błędu. **CPU** to główny procesor komputera. **CUDA** pozwala przyspieszyć część obliczeń na zgodnej karcie NVIDIA.

Instalator sprawdza sumy pobieranych komponentów. Domyślna lokalizacja programu to `C:\Program Files\MagisterVerbatim`. Wykaz i teksty licencji zapiszesz przyciskiem „Zapisz wykaz i teksty licencji…”. Jeśli instalacja się przerwie, kolejne uruchomienie może wykorzystać pliki, których sumy się zgadzają. [Pomoc przy instalacji](SUPPORT.md#problem-z-instalacją)

### Aktualizacja lub ponowna instalacja na Windows

Zamknij program i zrób kopię ważnych projektów. Uruchom instalator i potwierdź dotychczasowy folder programu. Projekty i modele pozostają dostępne. Sprawdź konfigurację w „Modele…”. Zapisany wynik otworzysz przez „Otwórz zapisany wynik…”. Gdy kolejki nie można wznowić, program może zaproponować nową próbę z tych samych nagrań.

### macOS arm64 — instalator online w DMG

1. **Pobierz pliki.** Wybierz `Magister-Verbatim-0.7.2-macOS-arm64-Setup.dmg` i `SHA256SUMS-macOS.txt`.
2. **Sprawdź sumę.** Otwórz Terminal, wpisz `shasum -a 256`, dodaj spację i przeciągnij pobrany plik DMG z Findera do Terminala. Naciśnij Return. Porównaj wynik z wierszem zawierającym nazwę DMG w pliku `SHA256SUMS-macOS.txt`.
3. **Uruchom instalator.** Otwórz DMG w Finderze i kliknij **Install Magister Verbatim**. Jeżeli macOS wyświetli ostrzeżenie o weryfikacji dewelopera, postępuj zgodnie z [instrukcją dotyczącą ochrony macOS](docs/MACOS.md#komunikat-ochrony-macos).
4. **Zainstaluj program.** W oknie instalatora kliknij **Zainstaluj**. Zostaw obraz DMG zamontowany do końca instalacji.
5. **Otwórz program.** W Finderze wybierz **Idź → Idź do folderu…**, wpisz `~/Applications` i otwórz **MagisterVerbatim**. Kliknij „Modele…” i przejdź do [pierwszej transkrypcji](#5-pierwsza-transkrypcja-w-pięciu-krokach).

Przy aktualizacji zamknij program, zrób kopię ważnych projektów i uruchom instalator. Dane i modele są zapisywane osobno. [Aktualizacja i diagnostyka macOS](docs/MACOS.md)

## 4. MODELE I KONFIGURACJA PROGRAMU

Magister Verbatim wykorzystuje kilka rodzajów modeli. Każdy odpowiada za inny etap opracowania wywiadu. Przed pierwszą transkrypcją należy przygotować co najmniej jeden model rozpoznawania mowy. Pozostałe funkcje są opcjonalne.

### Model ASR (Automatic Speech Recognition) – rozpoznawanie mowy
Przekształca dźwięk z nagrania w tekst. Dostępne są modele z rodziny Whisper oraz Wav2Vec2 PL. Mniejsze modele zajmują mniej miejsca na dysku, mają niższe wymagania sprzętowe i pozwalają szybciej rozpocząć pracę. Większy model może trafniej rozpoznawać mowę, ale zwykle potrzebuje więcej pamięci i czasu. Wyniki najlepiej porównać na krótkiej próbce własnego nagrania. Wynik zależy również od charakteru nagrania. Opcja „Pokaż więcej modeli rozpoznawania mowy” pozwala wyświetlić dodatkowe modele. Model Wav2Vec2 PL jest przeznaczony do rozpoznawania mowy w języku polskim i nie dodaje do tekstu interpunkcji.

### Model LLM (Large Language Model) – duży model językowy
Służy do automatycznej redakcji tekstu uzyskanego za pomocą modelu ASR. W zależności od wybranego wariantu redakcji może np. poprawiać interpunkcję, porządkować zapis wypowiedzi lub usuwać zbędne wypełniacze. LLM otrzymuje tekst transkrypcji, a nie nagranie dźwiękowe, dlatego nie jest w stanie samodzielnie sprawdzić, czy jego zmiany odpowiadają temu, co rzeczywiście powiedział rozmówca.

Do wyboru są modele Bielik i Mistral. Instalacja modelu LLM jest opcjonalna. Wybranie opcji „Bez instalacji LLM” pozwala nadal korzystać z automatycznej transkrypcji, odsłuchu, ręcznej korekty i eksportu dokumentów. Jeżeli model LLM jest już zainstalowany, można również zrezygnować z jego użycia w konkretnym zadaniu, wyłączając redakcję LLM. Funkcja redakcji jest przeznaczona do tekstów w języku polskim.

### Model rozróżniania głosów (diaryzacja mówców)
Opcja „Pobierz Community-1 do rozpoznawania mówców” umożliwia przygotowanie modelu, który pomaga ustalić, kiedy w nagraniu mówi jeden, a kiedy drugi rozmówca. Model nie ustala tożsamości tych osób. Aby pobrać model, trzeba posiadać konto w serwisie Hugging Face, zaakceptować warunki dostępu do modelu i podać w kreatorze token z uprawnieniami odczytu, który umożliwia jego pobranie. Token jest potrzebny do pobrania plików. Warunki dostępu można otworzyć za pomocą przycisku „Warunki modelu”. Jeżeli nie potrzebujesz tej funkcji, możesz ją pominąć.

### Przygotowanie modeli

1. Otwórz „Modele…” i wybierz profil obliczeniowy. Na Windows dostępne są „Procesor i pamięć RAM” oraz „Karta graficzna (CUDA…)”. Na Macu wybierz „Procesor (Apple Silicon)” albo „Apple Metal (redakcja LLM)”.
2. Wybierz model ASR i zdecyduj, czy potrzebujesz automatycznego rozróżniania głosów. Przy pierwszej konfiguracji kreator wybiera „Bez instalacji LLM”. Jeśli chcesz redagować tekst modelem, wybierz go w kreatorze i włącz „Redaguj tekst modelem językowym (LLM)” w transkrypcji.
3. Sprawdź wymagania dotyczące miejsca na dysku. Użyj „Wybierz…” przy polu folderu modeli, jeśli chcesz zapisywać je w innym miejscu.
4. Kliknij „Przygotuj i sprawdź modele”. Kreator pobierze brakujące pliki, sprawdzi ich integralność oraz wykona próbę uruchomienia wybranego zestawu modeli. Do tej czynności potrzebny jest dostęp do Internetu, jeżeli wymagane pliki nie zostały wcześniej pobrane.
5. Po pomyślnym zakończeniu sprawdzenia możesz rozpocząć pracę offline. Gotowość modeli odnosi się do wybranej konfiguracji i profilu obliczeniowego. Przed rozpoczęciem pracy z inną konfiguracją sprawdź jej gotowość.

Jeżeli przerwiesz przygotowanie modeli przyciskiem „Anuluj”, zweryfikowane pliki pobrane do tego momentu zostaną zachowane.

Przycisk „Licencje i źródła modeli” otwiera informacje o warunkach korzystania z modeli i ich autorach. Zwróć na nie szczególną uwagę, jeżeli pracujesz z nagraniami wywiadów zawierającymi dane osobowe. Warunki niektórych modeli językowych ograniczają przetwarzanie takich danych również na komputerze użytkownika. Więcej informacji znajduje się w sekcji 11 oraz w plikach THIRD_PARTY.md i docs/DEPENDENCIES.md.

## 5. PIERWSZA TRANSKRYPCJA W PIĘCIU KROKACH

Na pierwszą próbę wybierz [syntetyczne nagranie testowe](https://github.com/Magister-Verbatim/Mgr.Verbatim/blob/v0.7.2/fixtures/publication.wav). Na GitHubie otwórz plik i wybierz pobranie surowego pliku (**Download raw file**). Poniższe kroki prowadzą od przygotowania modelu do zapisu dokumentu Word.

Whisper tiny i base pozwalają szybko wypróbować program, ale mogą pomijać lub zmieniać negacje, liczby i nazwy własne. Do pracy z wywiadem dobierz model do dostępnej pamięci i czasu przetwarzania. Jeśli sprzęt pozwala, porównaj większy model na krótkiej próbce z tekstem wzorcowym. Odsłuchaj każdy fragment, który zamierzasz cytować.

1. Otwórz „Modele…”. Wybierz profil procesora, zaznacz „Pokaż więcej modeli rozpoznawania mowy” i wybierz Whisper tiny. Ustaw „Bez instalacji LLM” oraz odznacz „Pobierz Community-1 do rozpoznawania mówców”.

2. Kliknij „Przygotuj i sprawdź modele”. Poczekaj, aż kreator pobierze wymagane pliki i zakończy sprawdzanie konfiguracji. Po pomyślnym sprawdzeniu modeli możesz wykonać transkrypcję bez dostępu do Internetu.

3. W karcie „Projekty” wybierz „Nowy projekt…”, wpisz nazwę i zapisz projekt. Następnie kliknij „Przejdź do transkrypcji”. Dodaj jedno lub więcej nagrań, sprawdź język i tryb dźwięku, a następnie wybierz „Transkrybuj oczekujące nagrania”.

4. Wybierz nagranie i kliknij „Otwórz w Kontroli”. Jeśli przetwarzanie się nie powiodło, wybierz nagranie, przeczytaj komunikat, popraw ustawienia i kliknij „Ponów transkrypcję”.

5. Po zakończeniu pracy nad tekstem kliknij „Przejdź do eksportu”, a następnie „Zapisz dokument Word…”. Otwórz zapisany dokument i sprawdź jego treść, podpisy rozmówców oraz informacje o tym, które fragmenty zostały zweryfikowane z nagraniem.

## 6. TRANSKRYPCJA I KOLEJKA NAGRAŃ

Program obsługuje lokalne pliki WAV, MP3, M4A i MP4. W pliku wideo przetwarza ścieżkę dźwiękową. Jeśli plik ma kilka ścieżek, wybierz właściwą przy dodawaniu albo użyj „Zmień ścieżkę…” po zaznaczeniu nagrania.

Nazwany projekt zapisuje się przed dodaniem plików. Nad listą w „Transkrypcji” widać jego nazwę. Możesz wrócić do projektu i przetwarzać jego nagrania kolejno. „Usuń z listy” usuwa nagranie z listy transkrypcji. Plik źródłowy i wyniki zapisanych prób pozostają dostępne.

### Ustawienia transkrypcji

- Profil obliczeniowy dla nowego zadania wybierzesz w „Transkrypcji”. Windows pokazuje „Procesor (CPU)” i „GPU (CUDA)”, a Mac pokazuje „Procesor (Apple Silicon)” i „Apple Metal (redakcja LLM)”. Przycisk „Sprawdź ponownie” aktualizuje gotowość modeli dla wybranego profilu.

- „Folder wyników” wskazuje miejsce zapisu kolejnych prób, ich plików i poprawek z Kontroli. Domyślnie podkatalog `Magister Verbatim wyniki` znajduje się w katalogu `Documents` w folderze domowym.

- „Redaguj tekst modelem językowym (LLM)” – po włączeniu tej opcji program najpierw rozpoznaje mowę za pomocą modelu ASR, a następnie przekazuje uzyskany tekst do przygotowanego modelu językowego w celu redakcji. Jeżeli opcja jest wyłączona, wynikiem jest tekst rozpoznany przez ASR, który można samodzielnie sprawdzić i poprawić. Funkcja redakcji LLM jest przeznaczona do języka polskiego.

- „Warianty redakcji” – umożliwia przygotowanie kilku wersji redakcji tego samego tekstu uzyskanego z ASR. Wariant „Konserwatywny” kładzie nacisk na zachowanie treści wypowiedzi, poprawę interpunkcji i uporządkowanie zapisu. Wariant „Bardziej czytelny” dopuszcza m.in. ograniczenie niektórych wypełniaczy językowych. Wariant „Jeszcze bardziej wygładzony” pozwala modelowi na dalszą ostrożną redakcję. Każdy z wariantów może zawierać błędy lub niepożądane zmiany, dlatego należy sprawdzić go z nagraniem źródłowym.

- „Język nagrania” ustaw przed uruchomieniem transkrypcji. Możesz wybrać „Polski” lub „Angielski (tryb eksperymentalny)”. Do angielskiego wybierz Whisper. Automatyczna redakcja tekstu działa dla polskiego.

- „Nazwa pierwszego mówcy” i „Nazwa drugiego mówcy” są w „Dodatkowych ustawieniach”. Nazwy odpowiadają pierwszym wypowiedziom rozpoznanych mówców. Po transkrypcji możesz je zmienić w „Kontroli”. Rozpoznawanie mówców przypisuje wypowiedzi w nagraniu, bez ustalania tożsamości osób.

- „Tryb dźwięku” określa użycie kanałów wybranej ścieżki. „Wspólny miks” łączy kanały. „Lewy (kanał 1)” i „Prawy (kanał 2)” wybierają jeden kanał. „Osobne mikrofony stereo” jest przeznaczony do nagrań dwukanałowych, w których rozmówcy mają osobne kanały.

- „Ogranicz powtórzenia między kanałami” jest dostępne w „Dodatkowych ustawieniach” dla osobnych mikrofonów stereo. Pomaga ograniczyć powtórzenia, które powstały, gdy oba mikrofony zarejestrowały ten sam głos. Przy bardzo cichym głosie porównaj wyniki z włączoną i wyłączoną opcją.

- „Słownik terminów (TXT)” w „Dodatkowych ustawieniach” podaje modelowi Whisper wskazówki dotyczące np. nazw własnych. Zapisz po jednym terminie w wierszu w pliku UTF-8 o długości do 20 000 znaków. Poprawny zapis nadal warto sprawdzić z nagraniem.

### Uruchamianie, wstrzymywanie i ponawianie

- „Transkrybuj oczekujące nagrania” rozpoczyna przetwarzanie kolejnych nagrań.
- „Wstrzymaj transkrypcję” zatrzymuje przetwarzanie, gdy program dotrze do najbliższego momentu, w którym może bezpiecznie zapisać stan pracy. Zatrzymanie nie zawsze następuje natychmiast.
- „Wznów transkrypcję” pozwala kontynuować zadanie z wykorzystaniem wcześniej zapisanych wyników, pod warunkiem zgodności nagrania, ustawień i wersji kompilacji programu.
- „Anuluj transkrypcję” przerywa dalsze przetwarzanie. Zapisane do tego momentu wyniki częściowe pozostają dostępne w projektach.

Jeśli próba się nie powiedzie, zaznacz nagranie. Pod listą pojawi się komunikat z przyczyną lub wskazówką, co sprawdzić. Popraw ustawienia i kliknij „Ponów transkrypcję”. Możesz też ponowić ukończone nagranie z innym modelem lub ustawieniami. Każde ponowienie zapisuje nową próbę dla tego samego nagrania.

## 7. PROJEKTY I WCZEŚNIEJSZE TRANSKRYPCJE

„Nowy projekt…” tworzy nazwany projekt, który możesz później otworzyć przez „Przejdź do transkrypcji”. Rozwiń projekt na liście, aby zobaczyć zapisane wyniki prób. Poniższe operacje dotyczą zaznaczonego wyniku. Na Windows użyj Ctrl+N lub Ctrl+O, a na macOS ⌘N lub ⌘O.

Aby zmienić nazwę, zaznacz jeden projekt i kliknij „Zmień nazwę projektu…”. Użyj nazwy dopuszczalnej jako nazwa folderu. Nazwy różniące się tylko wielkością liter są traktowane jako takie same. Zmiana obejmuje cały folder projektu w katalogu danych aplikacji. Nagrania i foldery prób transkrypcji są nadal dostępne w swoich dotychczasowych lokalizacjach. Starszy projekt otrzyma własny folder przy pierwszej zmianie nazwy.

Z każdej karty możesz otworzyć tę instrukcję przyciskiem „Wyświetl instrukcję” obok „Modele…” i „Zamknij”.

### W zakładce „Projekty” można korzystać z następujących funkcji

- „Otwórz zapisany wynik…” wczytuje folder jednej próby zawierający plik `manifest.json`. Przenosząc wynik na inny komputer lub dysk, skopiuj cały folder i zachowaj dostęp do oryginalnego nagrania.

- „Otwórz w Kontroli” – otwiera wybraną transkrypcję do odsłuchu i ręcznej korekty. Ten sam efekt można uzyskać, klikając dwukrotnie pozycję na liście projektów.

- „Wznów przetwarzanie” – pozwala sprawdzić możliwość kontynuowania pracy nad projektem, którego przetwarzanie zostało przerwane, z uwzględnieniem stanu jego kolejki.

- „Otwórz folder wyników” – otwiera folder z plikami projektu w Eksploratorze Windows lub Finderze.


- „Usuń tylko wpis z listy” ukrywa zaznaczony wynik. Możesz go przywrócić przez „Otwórz zapisany wynik…”.

- „Przenieś foldery projektów do Kosza…” przenosi foldery zaznaczonych wyników wraz z ich poprawkami. Aby zaznaczyć kilka wyników, użyj Shift lub Ctrl na Windows, a na Macu Shift lub ⌘. Przed potwierdzeniem sprawdź listę folderów.

## 8. KONTROLA I KOREKTA TRANSKRYPCJI Z NAGRANIEM

Kontrola służy do porównania automatycznie rozpoznanego lub zredagowanego tekstu z treścią nagrania. Umożliwia samodzielną korektę transkrypcji, ocenę sugestii modelu językowego oraz zapisanie informacji o tym, które fragmenty zostały rzeczywiście sprawdzone przez użytkownika.

1. W polu „Wariant” wybierz wersję transkrypcji, którą chcesz sprawdzić. Na liście fragmentów możesz wyszukiwać tekst i przechodzić do określonych momentów nagrania. Filtr „Bez potwierdzenia odsłuchu” ułatwia odnalezienie fragmentów, które nie zostały jeszcze oznaczone jako sprawdzone. Filtr „Z ostrzeżeniami lub sugestiami” pomaga odnaleźć miejsca, w których program sygnalizuje niepewność lub proponuje zmiany. Brak ostrzeżenia nie oznacza, że transkrypcja jest na pewno poprawna.

2. Odsłuchaj wybrany fragment, korzystając z przycisków „Odtwórz lub wstrzymaj”, „−5 s” lub „Powtarzaj fragment”. Możesz wybrać dostępne źródło audio, urządzenie odtwarzające oraz tempo od 0,5× do 2× z listy „Prędkość odtwarzania”. Informacja o czasie i podpisie rozmówcy pomaga odnaleźć właściwy fragment. Jeżeli nagranie źródłowe jest niedostępne lub zostało zmienione, zwróć uwagę na komunikat wyświetlany przy odsłuchu oraz informacje o wcześniejszych potwierdzeniach odsłuchu.

3. Wprowadzaj własne zmiany w edytorze transkrypcji. Po włączeniu opcji „Pokaż zmiany” program wyświetla proponowane usunięcia w kolorze czerwonym, wstawienia w kolorze zielonym, a zmiany wprowadzone przez użytkownika w kolorze niebieskim. Nadal możesz samodzielnie edytować tekst. Przycisk „Przywróć tekst automatyczny” przywraca automatycznie przygotowany tekst bieżącego fragmentu. Funkcje „Cofnij zmianę” i „Ponów zmianę” są dostępne również za pomocą klawiatury.

4. Aby sprawdzić propozycje redakcji, skorzystaj z przycisku „Następna sugestia”, który pozwala przechodzić do kolejnych proponowanych zmian w obrębie bieżącej wypowiedzi. Przycisk „Odrzuć sugestię” zapisuje decyzję o jej odrzuceniu. Opcja „Zastosuj sugestię…” pozwala wprowadzić wybraną propozycję po sprawdzeniu miejsca, którego dotyczy. Jeżeli własna poprawka i sugestia modelu dotyczą tego samego miejsca, pierwszeństwo mają zmiany wprowadzone przez użytkownika.

5. Jeżeli nie chcesz uwzględniać określonego fragmentu w dokumencie eksportowanym po kontroli, wybierz „Pomiń w eksporcie”. Nie powoduje to usunięcia jego pierwotnej treści ani historii korekty z projektu. Fragment można ponownie uwzględnić za pomocą przycisku „Uwzględnij w eksporcie”. Jeżeli zamiast wykluczyć fragment pozostawisz go w transkrypcji, ale usuniesz całą jego treść z edytora, dokument DOCX będzie zawierał informację, że tekst został usunięty podczas kontroli.

6. Po sprawdzeniu fragmentu wybierz „Potwierdź odsłuch i przejdź dalej” lub „Potwierdź odsłuch”. Program zapisze w ten sposób Twoją deklarację, że treść danego fragmentu została porównana z nagraniem. Zatwierdzenie nie jest automatyczną oceną poprawności tekstu przez program. Jeżeli ponownie zmienisz tekst zatwierdzonego fragmentu, należy sprawdzić go z nagraniem i ponownie zatwierdzić. Przycisk „Cofnij potwierdzenie odsłuchu” umożliwia wycofanie wcześniejszej deklaracji. Informacja o stanie zapisu jest wyświetlana w edytorze.

Przy krótkim fragmencie „Kontrola” pokazuje jego miejsce w tekście rozpoznanym z nagrania. Możesz odsłuchać całe zdanie lub dostępny kontekst. Ostrzeżenie „Możliwe zapętlenie ASR” wskazuje powtarzający się tekst do sprawdzenia z nagraniem. O poprawce decydujesz podczas odsłuchu.

W oknie otwieranym przez „Ustawienia kontroli…” możesz zmienić sposób grupowania fragmentów, włączyć „Pokaż tekst przed redakcją” i zapisać ocenę wybranej sugestii. Pole „Prywatne uwagi” zapisuje notatki w projekcie.

Przy podpisie „Rozmówca nieustalony” kliknij „Przypisz mówcę…”. Wybierz osobę z listy lub wpisz nową nazwę. Przypisanie obejmuje tę wypowiedź w bieżącym wariancie i pojawi się w dokumencie Word. Możesz je zmienić lub przywrócić oznaczenie automatyczne.

Aby zmienić lub zamienić nazwy dwóch rozmówców w całym otwartym wyniku nagrania, wybierz „Zmień nazwy rozmówców…”. Program zapisze podpisy oraz utworzy nową wersję wyników automatycznych. Wcześniej zapisane dokumenty Word zachowają dotychczasowe podpisy.

## 9. EKSPORT WYNIKÓW I UDOSTĘPNIANIE TRANSKRYPCJI

Magister Verbatim pozwala zapisać zarówno ostateczny tekst po ręcznej korekcie, jak i wyniki automatycznego przetwarzania oraz dodatkowe pliki dokumentujące przebieg pracy nad transkrypcją.

### „Zapisz dokument Word…” w panelu „Dokument po kontroli”
Tworzy dokument Word zawierający aktualną wersję tekstu po wprowadzeniu poprawek użytkownika oraz informacje o zakresie potwierdzonego odsłuchu. Kolejne fragmenty tej samej osoby tworzą jeden blok tekstu. Pod nazwą mówcy widnieje szary zakres od początku do końca wypowiedzi i informacja o potwierdzonym odsłuchu. Przy częściowym odsłuchu dokument podaje liczbę sprawdzonych odcinków.

### „Więcej opcji eksportu” → „Odtwórz wyniki automatyczne i panel HTML…”
Automatyczne przetwarzanie zapisuje pliki DOCX, TXT i JSON, audyt źródła oraz panel `05_KONTROLA.html`. Redakcja zapisuje także warianty tekstu i rejestr zmian, w tym CSV. Opcja odtwarza te pliki z zapisanych danych i wskazuje nowy podfolder w „manual_exports” w folderze wyniku. Ręczne poprawki zapisuj przez „Zapisz dokument Word…” w panelu „Dokument po kontroli”.

### Panel HTML
Plik `05_KONTROLA.html` działa lokalnie w przeglądarce. Możesz edytować tekst, zapisywać i wczytywać kopie JSON oraz eksportować DOCX. Aby odsłuchiwać fragmenty i potwierdzać odsłuch, wybierz ścieżkę i kliknij „Wybierz i sprawdź plik…”. Panel porówna zawartość pliku z nagraniem z projektu. Do czasu weryfikacji wcześniejsze potwierdzenia pozostają w zapisie kontroli jako historyczne. Jeśli przeglądarka nie może odczytać lub sprawdzić pliku, użyj „Kontroli” w Magister Verbatim. Panel możesz odtworzyć z karty „Eksport”.

Autozapis szkicu jest domyślnie wyłączony. Jeśli go włączysz, poprawki i uwagi zostają w profilu przeglądarki. Użyj „Usuń szkic z tej przeglądarki”, aby go usunąć i wyłączyć autozapis. Usunięcie projektu lub danych programu nie obejmuje szkiców. W starszych panelach wyczyść dane witryn w odpowiednim profilu przeglądarki. Plik 05_KONTROLA.html zawiera pełną ścieżkę nagrania, treść wywiadu i identyfikatory projektu. Uwzględnij to przy jego udostępnianiu.

### „Więcej opcji eksportu” → „Zapisz prywatną kopię poprawek (JSON)…”
Zapisuje do osobnego pliku JSON stan kontroli otwartego wariantu, w tym poprawki, potwierdzenia odsłuchu, prywatne uwagi i decyzje. Użyj tej opcji przed przeniesieniem pracy lub przywróceniem starszego zapisu. Kopia może zawierać treść wywiadu i prywatne notatki.

### „Więcej opcji eksportu” → „Wczytaj kopię poprawek (JSON)…”
Wczytuje zgodną kopię do otwartego wyniku i wariantu. Program sprawdza zgodność pliku przed wyświetleniem prośby o potwierdzenie. Po zatwierdzeniu kopia zastępuje bieżący stan kontroli. Wczytanie można cofnąć.

### „Eksportuj dane projektu…”
W karcie „Eksport” wybierz projekt i zapisz ZIP z historią prób, komunikatami o błędach, ustawieniami i dostępnymi wynikami modeli. Pakiet może zawierać tekst przed i po redakcji, zapis poleceń i odpowiedzi LLM oraz podział wypowiedzi między mówców. Działa też po nieudanej próbie, przed otwarciem wyniku w „Kontroli”. ZIP zawiera pliki JSON. Nagrania audio pozostają poza pakietem.

„Więcej opcji eksportu” → „Zapisz raport techniczny (JSON)…” zapisuje dane bieżącego stanowiska. Dla zapisanego wyniku raport podaje osobno wersję i build próby oraz aplikacji zapisującej raport, a także czasy etapów i kody błędów, jeśli są dostępne. Pomija treść rozmowy i ścieżki do nagrań. Możesz go zapisać także bez otwartego wyniku.

Pamiętaj, że dokument DOCX, panel HTML, pliki JSON, dzienniki i całe foldery projektów mogą zawierać różne informacje. Niektóre z nich mogą ujawniać treści, które nie znalazły się w ostatecznej wersji transkrypcji. Przed udostępnieniem jakiegokolwiek pliku sprawdź jego zawartość, w szczególności treść wywiadu, podpisy rozmówców oraz prywatne notatki i informacje o poprawkach.

## 10. PRZECHOWYWANIE DANYCH, DIAGNOSTYKA I ODINSTALOWANIE

### Gdzie program zapisuje dane?

Magister Verbatim przechowuje ustawienia, rejestr projektów, listy nagrań, historię prób i domyślnie pobrane modele w folderach:

- Windows — `%LOCALAPPDATA%\MagisterVerbatim`
- macOS — `~/Library/Application Support/MagisterVerbatim`

Pole „Folder wyników” ustala miejsce zapisu prób, a folder modeli wybierasz w oknie „Modele…”. Aby przenieść wynik do kontroli na innym komputerze, zachowaj cały folder danej próby. Po zmianie systemu lub dysku może być konieczne wskazanie nowej ścieżki do nagrania.

### Dzienniki instalatora Windows

Instalator Windows zapisuje dzienniki w katalogu

```text
%LOCALAPPDATA%\MagisterVerbatimSetup\logs
```

lub w folderze konkretnego zadania instalacyjnego. Do tego folderu można przejść za pomocą przycisku „Otwórz dzienniki instalatora” w instalatorze.

Po pomyślnym zakończeniu instalacji instalator usuwa własne pliki robocze i pliki pobrane na potrzeby danego wydania. Po nieudanej lub przerwanej instalacji część plików pozostaje na dysku, aby ułatwić ustalenie przyczyny problemu lub ponowienie instalacji. Wcześniejsze zadania instalacyjne i archiwa są zachowywane.

### Co zrobić, gdy program nie rozpoczyna transkrypcji?

Jeśli „Transkrybuj oczekujące nagrania” jest nieaktywny, sprawdź, czy otwarto projekt, dodano oczekujące nagranie i zakończono bieżącą operację. Po błędzie zaznacz nagranie, przeczytaj komunikat i wybierz „Ponów transkrypcję” po korekcie ustawień. Przy problemie z modelem otwórz „Modele…” i sprawdź wybraną konfigurację.

Jeżeli nie działa odsłuch, sprawdź, czy program nadal ma dostęp do oryginalnego nagrania oraz czy w ustawieniach odsłuchu wybrano właściwe urządzenie audio. Dodatkowe informacje o diagnozowaniu problemów i korzystaniu z dzienników znajdują się w pliku SUPPORT.md.

### Odinstalowanie programu

Na Windows użyj przycisku „Odinstaluj” w EXE lub ustawień zainstalowanych aplikacji. Standardowy tryb usuwa program. Rozszerzony tryb pozwala także wybrać dane użytkownika, pobrane modele oraz pliki projektów do trwałego usunięcia.

Przed potwierdzeniem rozszerzonego odinstalowania dokładnie sprawdź listę plików i folderów przeznaczonych do usunięcia. Kopie ważnych wyników, projektów i oryginalnych nagrań przechowuj poza zestawem danych wybranym do usunięcia.

Na macOS zamknij Magister Verbatim i przenieś aplikację do Kosza. Katalog danych i foldery wyników pozostaną na dysku.

## 11. PRYWATNOŚĆ I WARUNKI KORZYSTANIA Z MODELI

Magister Verbatim wykorzystuje zasoby komputera do transkrypcji, kontroli i redakcji. Internet jest potrzebny do instalacji programu i pobrania modeli. Po przygotowaniu modeli można pracować offline.

Na Windows procesy odpowiedzialne za przetwarzanie są ograniczone regułami Zapory Windows. Na macOS profil systemowy ogranicza proces roboczy i jego narzędzia do komunikacji z własnym komputerem. Redakcja LLM przekazuje lokalnemu modelowi tekst transkrypcji. [Prywatność](docs/PRIVACY.md)

Lokalne przetwarzanie danych nie oznacza jednak, że wszystkie modele można wykorzystywać bez ograniczeń. Modele i biblioteki używane przez Magister Verbatim podlegają odrębnym licencjom lub warunkom korzystania ustanowionym przez ich dostawców.

Niektóre modele językowe podlegają warunkom ograniczającym przetwarzanie danych osobowych, także bez połączenia z Internetem. Dotyczy to m.in. warunków SpeakLeash wskazywanych w kreatorze przy modelach Bielik 3. Modele te są przeznaczone dla pełnoletnich użytkowników, a zgodnie z warunkami wskazanymi dla tych modeli nie należy przetwarzać za ich pomocą danych osobowych.

Jeżeli wywiad zawiera dane osobowe, a warunki wybranego LLM nie pozwalają na ich przetwarzanie, nie przekazuj temu modelowi tekstu zawierającego takie dane. Możesz zrezygnować z instalacji modelu językowego, wybierając „Bez instalacji LLM”, albo wyłączyć redakcję LLM w ustawieniach zadania, jeżeli model jest już zainstalowany. Nadal będzie możliwe wykonanie transkrypcji, samodzielne poprawienie tekstu oraz jego eksport.

Przed wyborem modelu zapoznaj się z aktualnymi warunkami jego dostawcy, informacjami wyświetlanymi w kreatorze oraz dokumentacją licencyjną programu.

Pamiętaj także o właściwym zabezpieczeniu lokalnych plików. Nagrania, projekty, poprawki, prywatne notatki i eksporty mogą zawierać informacje wrażliwe. Nie udostępniaj publicznie rzeczywistych wywiadów, kompletnych projektów ani tokenów dostępu do modeli.

Więcej informacji znajduje się w pliku docs/PRIVACY.md.

## 12. LICENCJA, AUTORSTWO I CYTOWANIE

Copyright (c) 2026 Piotr Lewulis

Kod własny Magister Verbatim jest udostępniany na licencji MIT. Licencja pozwala bezpłatnie używać, kopiować, modyfikować i rozpowszechniać oprogramowanie, także w zastosowaniach komercyjnych, pod warunkiem zachowania oznaczenia praw autorskich i tekstu licencji w kopiach lub istotnych częściach oprogramowania. Biblioteki, modele i inne komponenty pochodzące od zewnętrznych dostawców podlegają odrębnym warunkom.

Magister Verbatim jest udostępniany „as is” (w takiej postaci, w jakiej jest). W zakresie dopuszczalnym przez prawo autor nie udziela gwarancji i nie odpowiada za szkody wynikające z użycia programu, jego działania lub wyników. Zawsze sprawdzaj uzyskane transkrypcje, porównując je z nagraniami źródłowymi.

Jeżeli korzystasz z Magister Verbatim w pracy naukowej, proszę o wskazanie programu w publikacji z uwzględnieniem numeru faktycznie wykorzystanej wersji. Dla odtwarzalności badań warto opisać również wykorzystane modele ASR i LLM, ustawienia przetwarzania oraz sposób przeprowadzenia ręcznej kontroli transkrypcji.

### Sugerowany format cytowania wersji 0.7.2

Lewulis, P. (2026). Magister Verbatim: offline interview transcriptions (Version 0.7.2) [Computer software].

Metadane do cytowania są w [CITATION.cff](CITATION.cff).

Przy rozwoju Magister Verbatim korzystano z asystenta OpenAI Codex do tworzenia i modyfikowania kodu, testów automatycznych i dokumentacji. Autor określał wymagania, podejmował decyzje projektowe, sprawdzał działanie programu i odpowiada za wydanie.

### Dokumenty dotyczące licencji
- LICENSE – pełny, standardowy tekst licencji MIT w języku angielskim.
- Licencja.txt – dwujęzyczna informacja dla użytkownika, zawierająca uwagi dotyczące licencji i działania programu, polskie tłumaczenie licencji MIT oraz jej oryginalny tekst angielski.
- THIRD_PARTY.md – wykaz licencji i warunków korzystania z komponentów zewnętrznych i modeli.
- docs/DEPENDENCIES.md – szczegółowy wykaz zależności, wersji komponentów, źródeł pobierania oraz informacji licencyjnych.

Na Windows noty licencyjne są dostępne w folderze programu oraz w instalatorze pod przyciskiem „Zapisz wykaz i teksty licencji…”. Na macOS licencja programu oraz noty dotyczące dołączonych narzędzi i modeli znajdują się w zasobach aplikacji. [Wykaz licencji](THIRD_PARTY.md)

## 13. POZOSTAŁA DOKUMENTACJA

### W repozytorium projektu znajdują się również następujące dokumenty

- [Historia wydań](CHANGELOG.md)
- [Budowa na Windows](BUILDING.md)
- [Instalacja, budowa i testy na macOS](docs/MACOS.md)
- [Pomoc i diagnostyka](SUPPORT.md)
- [Pierwsze kroki](docs/USER_GUIDE.md) – od konfiguracji modeli do eksportu.

Zakres testów automatycznych opisują [testy na Windows](BUILDING.md#test-po-instalacji) i [testy na macOS](docs/MACOS.md#zakres-prób).

## 14. ZGŁOSZENIA

Uwagi, błędy i propozycje zmian zgłaszaj po polsku lub angielsku w [Issues](https://github.com/Magister-Verbatim/Mgr.Verbatim/issues), czyli w publicznym rejestrze projektu. Jeśli sprawa jest już zgłoszona, dopisz komentarz. W nowym zgłoszeniu podaj wersję programu, system, oczekiwany i rzeczywisty wynik oraz kroki odtworzenia. [Jak przygotować raport techniczny](SUPPORT.md#problem-w-działającej-aplikacji).

Zgłoszenia w publicznym repozytorium są widoczne dla wszystkich. Używaj przykładów syntetycznych. Pomiń prawdziwe nagrania, transkrypcje, projekty, dane osobowe, tokeny i nieoczyszczone logi.

Lukę bezpieczeństwa lub inną sprawę wymagającą poufności zgłoś na [mgr.verbatim@pm.me](mailto:mgr.verbatim@pm.me). Także w korespondencji prywatnej użyj przykładu syntetycznego.
