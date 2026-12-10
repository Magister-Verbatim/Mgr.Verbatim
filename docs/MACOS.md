# Magister Verbatim na macOS Apple Silicon

Magister Verbatim 0.7.2 wymaga Maca z Apple Silicon (M1 i nowsze) oraz macOS 14
Sonoma lub nowszego. Uruchom instalator online z obrazu DMG. Pobierze Pythona
od Astral, biblioteki z PyPI oraz programy FFmpeg i ffprobe bezpośrednio
z wydania Jellyfin FFmpeg. Biblioteki FFmpeg odtwarzacza pobierze z PyPI.
Instalator sprawdza sumy SHA-256 pobrań. Zapewnij miejsce na obraz DMG,
pobierane pliki, pliki tymczasowe i aplikację instalowaną w `~/Applications`.
Modele, nagrania i wyniki zajmują dodatkowe miejsce.

## Modele

Okno **Modele…** korzysta ze wspólnego katalogu z wersją Windows. Zachowano
warianty Whisper, polski wav2vec2, redakcję z modelami Bielik i Mistral oraz
automatyczne rozróżnianie rozmówców pyannote. Modele pobiera się osobno przy
pierwszym przygotowaniu. Pyannote wymaga zaakceptowania warunków modelu
w Hugging Face i podania własnego tokena odczytu w oknie konfiguracji.

- **Procesor (Apple Silicon)** uruchamia rozpoznawanie mowy, rozróżnianie
  rozmówców i opcjonalną redakcję na CPU.
- **Apple Metal (redakcja LLM)** wykorzystuje GPU Apple do redakcji tekstu.
  Rozpoznawanie mowy i rozróżnianie rozmówców nadal odbywają się na CPU.
- Przy 8 GB pamięci możesz spróbować uruchomić Whisper tiny na CPU bez
  redakcji i diaryzacji, jeśli masz dość wolnej pamięci. Przypisanie
  rozmówców z dwóch oddzielnych kanałów pozostaje dostępne. Wymagania
  w oknie modeli są szacunkowe.

Whisper tiny i base pozwalają szybko wypróbować program, ale mogą pomijać lub zmieniać negacje, liczby i nazwy własne. Do pracy z wywiadem dobierz model do dostępnej pamięci i czasu przetwarzania. Jeśli sprzęt pozwala, porównaj większy model na krótkiej próbce z tekstem wzorcowym. Odsłuchaj każdy fragment, który zamierzasz cytować.

## Pobranie i instalacja

Wersja 0.7.2 to wydanie przedpremierowe przeznaczone do testów. Instalator i aplikacja mają podpis ad hoc, bez certyfikatu Apple Developer ID i notaryzacji Apple.

1. Po opublikowaniu wydania pobierz DMG z przyrostkiem `-Setup.dmg` i plik `SHA256SUMS-macOS.txt`
   z tego samego wydania. Do testów w GitHub Actions otwórz udany przebieg
   **macOS Apple Silicon build**, pobierz artefakt o nazwie zaczynającej się od
   **Magister-Verbatim-macOS-arm64-** i rozpakuj ZIP. Jeśli otrzymasz pakiet od
   osoby prowadzącej test, rozpakuj przesłany ZIP w Finderze. Zawiera obraz DMG
   i plik z sumą kontrolną.
2. W Terminalu oblicz sumę przez `shasum -a 256 Magister-Verbatim-0.7.2-macOS-arm64-Setup.dmg`
   i porównaj ją z wpisem w `SHA256SUMS-macOS.txt`. Gdy suma się zgadza,
   zamknij działającą kopię programu, otwórz DMG w Finderze i kliknij
   **Install Magister Verbatim**. Instalacja wymaga Internetu.
3. Przy pierwszej próbie otwarcia instalatora macOS może poinformować, że Apple nie może sprawdzić, czy instalator zawiera złośliwe oprogramowanie, lub że nie można zweryfikować dewelopera. Jeśli ufasz źródłu i suma DMG się zgadza, wykonaj poniższe kroki.

   - Zamknij alert przyciskiem **Gotowe** (lub **OK**).
   - Z menu **** wybierz **Ustawienia systemowe → Prywatność i ochrona**. Przewiń do sekcji **Zabezpieczenia**.
   - Przy nazwie **Install Magister Verbatim** kliknij **Otwórz mimo to** i potwierdź **Otwórz**. Opcja pojawia się po próbie uruchomienia. Na Macu zarządzanym przez uczelnię lub pracodawcę może być niedostępna. Wtedy skontaktuj się z administratorem. [Instrukcja Apple](https://support.apple.com/pl-pl/102445)

4. Dokończ instalację i otwórz `~/Applications/MagisterVerbatim.app`. Jeśli macOS pokaże ten sam alert dla aplikacji, powtórz krok 3, tym razem wybierając **MagisterVerbatim** w sekcji **Zabezpieczenia**.
5. W oknie **Modele…** przygotuj wybraną konfigurację przez Internet. Następnie
   możesz odłączyć sieć i przetestować transkrypcję, kontrolę i eksport.

Dane aplikacji i domyślny magazyn modeli są w
`~/Library/Application Support/MagisterVerbatim`. Folder wyników wybiera się
w aplikacji. Instalator aktualizuje aplikację w `~/Applications` i zachowuje
te dane. Projekty przeniesione
z innego systemu ze starszymi ścieżkami bezwzględnymi mogą wymagać wskazania
nagrania w nowym miejscu.

Po przerwanej instalacji ponownie otwórz instalator z DMG. Jeśli inna instalacja jeszcze trwa, zaczekaj na jej zakończenie. Przy ponownej próbie instalator przywróci poprzednią aplikację, jeśli aktualizacja została przerwana w trakcie jej zastępowania. Pozostałe pliki robocze starszego instalatora zachowa osobno i zapisze ich lokalizację w dzienniku.

## Próba na fizycznym Macu i zbieranie dzienników

1. W menu Apple wybierz **Ten Mac** i zapisz wersję macOS oraz typ procesora.
   Użyj świeżego DMG wraz z sumą z tego samego przebiegu Actions. Weryfikację
   sumy i uruchomienie instalatora wykonaj według wcześniejszych kroków.
2. Po kliknięciu **Zainstaluj** zostaw DMG zamontowany do zakończenia instalacji.
   Instalator zapisuje osobny dziennik każdej próby w
   `~/Library/Logs/MagisterVerbatim`. Przycisk **Pokaż dziennik** w oknie błędu
   otwiera miejsce zapisu w Finderze.
3. Gdy instalator zakończy pracę, uruchom aplikację. Przygotuj **Whisper tiny**
   bez redakcji i bez rozróżniania rozmówców. Przetestuj krótki WAV z nagraniem
   testowym, odsłuch, zapis poprawek i eksport DOCX. Do tej próby wystarczy
   konfiguracja bez tokena Hugging Face.
4. Jeśli macOS zatrzyma otwarcie instalatora lub aplikacji, zrób zrzut całego
   komunikatu i zapisz godzinę próby. To samo zrób, gdy okno instalatora pokaże
   błąd lub przestanie odpowiadać. Zostaw DMG zamontowany, jeśli Finder go otworzył.
   Nie zmieniaj zabezpieczeń na potrzeby diagnostyki.

Jeśli po kliknięciu **Zainstaluj** macOS zgłosi, że „MagisterVerbatim” jest uszkodzony, wybierz **Anuluj** i w instalatorze kliknij **Pokaż dziennik**. Kod 137 zwykle oznacza przerwanie procesu sygnałem SIGKILL. Sam kod nie podaje przyczyny. Do zgłoszenia dołącz dziennik i raport diagnostyczny opisany poniżej. Opcja **Otwórz mimo to** z instrukcji instalacji dotyczy ostrzeżenia o nieweryfikowalnym wydawcy.

Zaraz po błędzie otwórz Terminal w katalogu rozpakowanego ZIP-a artefaktu
i wykonaj poniższą komendę. Skrypt jest dostępny też na zamontowanym DMG.

```sh
/bin/sh ./Diagnostyka-macOS.sh ./Magister-Verbatim-0.7.2-macOS-arm64-Setup.dmg
```

Możesz też wpisać w Terminalu `/bin/sh ` ze spacją na końcu, przeciągnąć plik
`Diagnostyka-macOS.sh`, dodać spację i przeciągnąć pobrany DMG. Jeśli DMG
jest niedostępny, uruchom skrypt bez ostatniego argumentu.

Skrypt zapisuje lokalny raport `diagnostyka.*` i wypisuje jego ścieżkę.
Raport zawiera informacje o systemie, wyniki sprawdzenia podpisu i polityki
dystrybucji oraz ostatnie zdarzenia macOS związane z pakietem. Przejrzyj go
przed udostępnieniem, bo może zawierać ścieżki z nazwą konta. Do zgłoszenia
dołącz zrzut komunikatu, raport i plik `install.*` z godziny próby, jeśli
powstał. Gdy macOS blokuje otwarcie samego instalatora, jego dziennik może
jeszcze nie istnieć. Oczekiwany podpis ad hoc może przejść sprawdzenie
integralności i jednocześnie otrzymać odmowę oceny dystrybucji.

Usunięcie aplikacji, projektów i danych nie obejmuje szkiców w profilu przeglądarki. Usuń je w panelu HTML lub wyczyść dane witryn w przeglądarce, jeśli używasz starszego panelu.

## Zakres prób

GitHub Actions buduje paczkę na macOS 15 i sprawdza docelowe minimum macOS 14.0
w nagłówkach binariów instalatora i aplikacji zainstalowanej z DMG.
Pakiet dla Maca używa PySide6 i Shiboken 6.9.3 ze względu na zgodność z Sonomą.
Standardowa dystrybucja Qt 6.9.3 jest objęta komunikatem o CVE-2026-8461.
Odtwarzacz korzysta z pięciu podmienionych bibliotek FFmpeg 7.1.5
z oficjalnego koła PySide6 Addons 6.11.3, zgodnie z zaleceniem Qt.
Test `macos_smoke.py` w obecnym CI na macOS 15 sprawdza załadowanie tej wersji.
Podczas ręcznej próby odtwarzania na macOS 14 potwierdź wersję bibliotek
z tego samego DMG.
[Komunikat Qt](https://www.qt.io/blog/security-advisory-cve-2026-8461)

Uruchomienie na Sonomie sprawdź na fizycznym Macu. Actions sprawdza blokadę
TCP i UDP dla IPv4 i IPv6 oraz dostęp do
wyłącznie prywatnego gniazda Unix, najpierw przed kompilacją, a potem w gotowej
aplikacji. Test gotowej paczki obejmuje zapytanie do małego modelu GGUF na CPU
z poprawnym kluczem lokalnym i odrzucenie niepoprawnego klucza. Obejmuje też
uruchomienie FFmpeg, zależności wav2vec2 i pyannote,
transkrypcję syntetycznej próbki modelem Whisper tiny, zapis poprawek i eksport
DOCX po częściowej kontroli, diagnostykę uszkodzonego wejścia, wczytanie WAV
w odtwarzaczu i uruchomienie obu okien Qt. Przetestuj na fizycznym Macu odsłuch i tempo,
zapis i ponowne otwarcie poprawek, eksport przed ukończeniem kontroli,
diagnostykę po nieudanej transkrypcji, model wav2vec2, pyannote i redakcję
LLM w obydwu trybach tam, gdzie pozwala na to pamięć.

Actions tworzy i montuje DMG, sprawdza podpis oraz brak binariów FFmpeg w
obrazie, po czym otwiera instalator przez ten sam systemowy mechanizm co Finder. W osobnym folderze testowym zatwierdza dialogi **Zainstaluj** i **Uruchom** oraz sprawdza, czy główne okno zainstalowanej aplikacji zapisało zrzut ekranu. Osobna próba sprawdza blokadę równoczesnej instalacji i odzyskiwanie poprzedniej wersji. Artefakt
zawiera DMG, sumę kontrolną, skrypt diagnostyczny i dokumenty licencyjne.
Do testów możesz udostępnić cały ZIP
artefaktu. Wydanie w Releases tworzy wydawca po testach.

Profil systemowy blokuje procesowi roboczemu i jego narzędziom dostęp do sieci
IP. Serwer redakcji komunikuje się przez gniazdo Unix w prywatnym katalogu
utworzonym na czas operacji. Osobny kreator pobiera modele przez HTTPS, a swój
serwer do sprawdzania modelu uruchamia z tym samym ograniczeniem sieci.
Do prób używaj syntetycznych nagrań.

Pełna próba uruchamia się po zmianie `main` lub przez **Actions → macOS Apple
Silicon build → Run workflow** dla wybranego refu. Porównaj commit przebiegu
z `BUILD-COMMIT.txt`. Artefakt `macos-test-candidate-*` przekazuje paczkę do
osobnego zadania instalacyjnego. Dla zaufanych przebiegów z `main`
po zaliczeniu prób dostępny jest artefakt `Magister-Verbatim-macOS-arm64-<SHA Git>`.

Przed testem offline uruchom zainstalowaną aplikację z ustawionym świeżym
`MAGISTER_VERBATIM_HOME` oraz argumentami `--publication-check --prepare-model
--output <nowy-katalog>`. Następnie uruchom binarium tej samej aplikacji z
`--macos-check --output <katalog-wyników> --llm-fixture <plik-GGUF>` jak w
workflow. Test transkrypcji wykorzystuje [ten sam syntetyczny WAV i Whisper
tiny](../fixtures/README.md) co Windows. Automatyczna próba na macOS 15 arm64
sprawdza nagłówki zgodności i zależności. Zgodność z macOS 14 wymaga
potwierdzenia na Apple Silicon z Sonoma. Przed wydaniem użyj tego samego DMG
o zapisanej sumie SHA-256 do prób instalacji, uruchomienia z kontroli
Gatekeepera, transkrypcji, odsłuchu i eksportu. Sprawdź również załadowaną
wersję bibliotek FFmpeg. Instalator i aplikacja używają podpisu ad hoc, bez
notaryzacji Apple.

## Budowa na Apple Silicon

Buduj na Apple Silicon w natywnym środowisku arm64. Przygotuj CPython 3.12,
CMake, Git, espeak-ng i narzędzia Xcode z kompilatorem Metal
(sprawdź `xcrun metal --version`). Przypięte zależności odczytaj z pliku blokady.
Uruchom polecenia w repozytorium lub po
rozpakowaniu archiwum źródłowego. Katalog budowy powinien być pusty.

```sh
mkdir -p build
python3.12 -m pip install --only-binary=:all: --no-deps --ignore-installed --dry-run \
  --platform macosx_14_0_arm64 --implementation cp --python-version 3.12 --abi cp312 \
  --report build/wheel-report.json -r packaging/macos/requirements.lock.txt
python3.12 tools/build_macos.py build/macos
python3.12 tools/build_macos_installer.py build/macos build/wheel-report.json build/macos-online
```

Raport zawiera adresy i sumy kół odpowiednich dla macOS 14 arm64. Przed utworzeniem instalatora budowa porównuje nazwy kół, wersje i sumy z zatwierdzonym plikiem `packaging/macos/requirements.hashes.json`.
Instalator i pliki towarzyszące trafiają do `build/macos-online`. Na Macu
użytkownika wystarczy systemowe środowisko uruchomieniowe z macOS. Xcode,
Homebrew i Python używane do budowy są potrzebne na stanowisku budującym.
Skrypt sprawdza architekturę i minimalny system dla dołączonych binariów oraz
weryfikuje podpis ad hoc. FFmpeg działa w osobnym procesie ograniczonym
profilem sieciowym i listą protokołów `file,pipe`. Serwer llama.cpp jest
budowany bez panelu webowego i opcjonalnego
HTTPS, ponieważ aplikacja korzysta z jego lokalnego API przez HTTP. Pobieranie
modeli nadal odbywa się przez HTTPS. Program przekazuje pyannote próbki
w pamięci, więc instalacja pomija TorchCodec i PyAV. Wersje bibliotek,
odnośniki do źródeł i noty są dostępne w paczce lub zasobach aplikacji.

- [Noty i źródła dostawców w paczce macOS](../packaging/macos/THIRD-PARTY.txt)
- [FFmpeg](https://ffmpeg.org/download.html)
- [llama.cpp b11815](https://github.com/ggml-org/llama.cpp/releases/tag/b11815)
- [Dystrybucja poza App Store](https://developer.apple.com/documentation/xcode/distributing-your-app-for-beta-testing-and-releases)
