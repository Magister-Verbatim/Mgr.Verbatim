# Budowa Magister Verbatim 0.7.2 na Windows

Buduj na Windows 10 lub 11 x64 z procesorem obsługującym AVX2. Zalecamy 16 GB RAM i około **40 GB wolnego miejsca** na czas przygotowania i instalacji, dodatkowo miejsce na modele i materiały. Skrypty korzystają z Windows PowerShell 5.1, .NET Framework 4.8, systemowych `curl.exe` i `tar.exe` oraz Internetu. Użyj krótkiego katalogu roboczego, np. `C:\mv-build`. Instalacja systemowa wymaga uprawnień administratora. Pakiet możesz przygotować na zwykłym koncie. Profile obliczeniowe i wymagania dla obu systemów opisuje [README](README.md).

Około 40 GB to zapas na chwilowe współistnienie pobranych archiwów, środowiska budowy, gotowego programu, MSI/CAB i kopii w miejscu instalacji. Przestrzeń ta obejmuje również zapas na tworzenie i rozpakowanie MSI/CAB. Po usunięciu plików tymczasowych sam program zajmuje kilka gigabajtów. Dokładny rozmiar zależy od konfiguracji.

Z tego samego repozytorium możesz zbudować pakiet dla Apple Silicon na Macu. [Instrukcja budowy na macOS](docs/MACOS.md#budowa-na-apple-silicon)

## Z wydania źródłowego

1. Rozpakuj archiwum do podkatalogu `source` w przeznaczonym na tę budowę katalogu roboczym.
2. Przejdź do rozpakowanego katalogu i uruchom poniższe polecenie z Windows PowerShell. Flaga `-ExecutionPolicy Bypass` obowiązuje tylko dla tego procesu.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\installer\prepare_windows.ps1 -Cache ..\downloads -PrepareOnly
```

Polecenie przygotowuje aplikację i pliki instalacyjne na komputerze użytkownika. Wynik jest w `..\dist\Magister-Verbatim-0.7.2\test-msi`. Pliki MSI i CAB muszą pozostać razem. Do zwykłej instalacji uruchom to samo polecenie bez `-PrepareOnly`. Folder programu możesz podać za pomocą `-InstallDirectory`. Instalator w razie potrzeby otworzy oryginalny instalator Visual C++ firmy Microsoft.

Parametr `-ComputeMode` przyjmuje `auto` (domyślnie, z przejściem na CPU po błędzie CUDA), `cpu` (pomija paczki CUDA) albo `gpu` (wymaga wszystkich paczek CUDA). Te same wartości można podać jako ostatni argument wywołania EXE `--prepare-only <katalog-roboczy> <cache> [auto|cpu|gpu]`.

Przy ręcznej budowie wariant CPU korzysta ze środowiska `..\build-env-cpu`, a wariant CUDA z `..\build-env`. Przy ponownej budowie samej aplikacji CPU uruchom `python .\tools\build_release.py --application-only --cpu-only` w środowisku CPU.

## Budowa instalatora EXE

Instalator online jest budowany przez kompilator C# dostarczany z .NET Framework 4.8. Na Windows x64 z Pythonem 3.12 przejdź do katalogu ze źródłami, w którym jest podkatalog `tools`. Uruchom polecenie w PowerShell.

```powershell
python .\tools\build_online_setup.py ..\release-assets
```

Polecenie generuje EXE, osadzone w nim archiwa źródeł i licencji oraz `SHA256SUMS.txt`. Pliki trafiają do sąsiedniego katalogu. EXE pobiera przypięte pakiety i buduje lokalnie MSI oraz CAB. W GitHub Actions te same pliki trafiają do artefaktu **Magister-Verbatim-Windows-x64-<SHA Git>** w workflow **Windows source and installer integrity**.

Środowisko budowy obsługuje głęboko zagnieżdżone pliki wheel na domyślnych ustawieniach Windows. W `_internal/resources/licenses/<składnik>/` archiwum `wheel-notices.zip` zawiera teksty licencji z kół, a `source-notices.zip` zawiera zarchiwizowane drzewa licencji z repozytorium. Oba zachowują oryginalne ścieżki wewnętrzne. Plik `_internal/resources/licenses/components.json` wskazuje archiwa i pozostałe teksty licencji.

Aby przygotować samą aplikację z wcześniej uzupełnionego środowiska, uruchom w nim `python .\tools\build_release.py --application-only`. Proces porównuje bytecode GUI i procesu roboczego ze źródłami. Wariant bez tej opcji tworzy również MSI/CAB. Przypięte wejścia i środowisko przygotujesz poleceniem PowerShell z poprzedniej sekcji.

EXE pokazuje licencję MIT oraz wykazy licencji bibliotek i modeli przed pobraniem. Po akceptacji to samo okno pokazuje jeden pasek 0–100% dla przygotowania, pobierania, budowy, instalacji i sprzątania, z krótkim opisem bieżącego etapu. Łączny procent jest orientacyjny: etapy mają stałe udziały, a część narzędzi podaje tylko granice etapów. Pasek nie zeruje się między etapami; 100% oznacza również ukończone sprzątanie. Windows prosi o uprawnienia do zapisania programu i ustawienia reguł zapory. Osobne okno Microsoft może się pojawić przy uzupełnianiu środowiska Visual C++. Po zakończeniu możesz wyświetlić README albo uruchomić Magister Verbatim z ekranu instalatora.

Po udanej instalacji z EXE usuwane są wyłącznie katalog roboczy tej instalacji oraz znane zależności pobrane dla bieżącego wydania. Małe dzienniki pozostają w `%LOCALAPPDATA%\MagisterVerbatimSetup\logs\install-<identyfikator>`. Starsze katalogi robocze, archiwa i nieznane pliki cache nie są usuwane. Przy błędzie lub anulowaniu pliki pozostają do diagnostyki i ponowienia pobrań; brak możliwości posprzątania po sukcesie jest wyraźnie komunikowany. Tryb `--prepare-only` i ręczne przygotowanie ze źródeł zachowują wynik, środowisko i cache do dalszej budowy.

W głównym oknie EXE jest również przycisk „Odinstaluj”. Jest aktywny po wykryciu zainstalowanego Magister Verbatim. Prowadzi bezpośrednio do ustalenia zakresu usuwania z dotychczasowego MSI, z pominięciem powtórnego menu instalacji/naprawy. Modele i projekty są domyślnie zachowywane. Po potwierdzeniu widać tylko postęp Windows Installer; główne okno EXE pokazuje stan trwającej operacji. Ta ścieżka nie pobiera bibliotek, nie buduje programu i nie wymaga zaznaczenia zgody na instalację. Jeżeli program nie jest zainstalowany, przycisk pozostaje widoczny i nieaktywny.

Przed pobieraniem plików instalator EXE wyświetla folder programu do potwierdzenia. Przy pierwszej instalacji możesz zmienić ścieżkę. Przy ponownej instalacji 0.7.2 i naprawie instalator używa folderu zarejestrowanej instalacji.

## Test pakietu przygotowanego lokalnie

Po budowie w trybie PrepareOnly zachowaj plik MSI i wszystkie pliki CAB w tym samym katalogu. Zainstaluj wymagane środowisko Visual C++, jeżeli nie jest jeszcze dostępne na stanowisku. Sam pakiet MSI/CAB można uruchomić bez połączenia z Internetem. Model potrzebny do transkrypcji przygotuj wcześniej w oknie „Modele…”.

## Test po instalacji

W GitHub Actions przebiegi dla `main` i przebiegi ręczne budują instalatory
z commita wskazanego w `BUILD-COMMIT.txt`. Końcowe artefakty kandydatów mają SHA w nazwie i są udostępniane przez CI tylko dla przebiegów z `main`. W przebiegu ręcznym wybierz ref
i sprawdź jego SHA. Artefakt `windows-test-candidate-*` jest wejściem do prób.
Artefakt **Magister-Verbatim-Windows-x64-<SHA Git>** jest dostępny po sprawdzeniu
osadzonych archiwów, przygotowaniu MSI/CAB, instalacji i teście CPU.

Tryb `--prepare-release <katalog-roboczy> <cache> cpu` przygotowuje z EXE
MSI o identyfikatorach wersji produkcyjnej. Do prób instalacji użyj
osobnej maszyny wirtualnej. Tryb `--prepare-only` przygotowuje pakiet
o izolowanych identyfikatorach.

Po zainstalowaniu wariantu CPU w maszynie testowej przejdź w PowerShell
do `versions/<wersja>-<build>` w miejscu instalacji i użyj świeżego
katalogu danych.

```powershell
$env:MAGISTER_VERBATIM_HOME = Join-Path $env:TEMP ('mv-data-' + [guid]::NewGuid())
$log = $env:MAGISTER_VERBATIM_HOME
$bootstrap = (Resolve-Path .\gui_bootstrap.pyc).Path
Start-Process -Wait .\MagisterVerbatim-Prepare.exe -ArgumentList "`"$bootstrap`" prepare --publication-check --prepare-model --output `"$log-model`""
Start-Process -Wait .\MagisterVerbatim.exe -ArgumentList "`"$bootstrap`" gui --publication-check --output `"$log-result`""
```

Na zwykłym stanowisku można odłączyć sieć po przygotowaniu modelu.
W CI sprawdzany jest profil zapory zainstalowanej aplikacji oraz praca
procesu roboczego z blokadą sieci. Wyniki są w pliku `result.log` w każdym
z katalogów wyjściowych. Próba wykorzystuje [syntetyczny WAV i przypięty
Whisper tiny](fixtures/README.md). Obejmuje zapis poprawki, ponowne
otwarcie wyniku, DOCX i oczekiwany błąd AUDIO. Kontrole trybów instalatora
`auto`, `cpu`, `gpu` sprawdzają wybór i pobieranie zależności. Próby na
Windows 10 lub 11, aktualizacja istniejącej instalacji, rzeczywiste
obliczenia GPU i interakcje z UAC wymagają osobnego stanowiska.


Wykonaj próbę instalacji i deinstalacji na osobnym stanowisku Windows z danymi syntetycznymi. Przy odinstalowaniu pozostaw domyślny zakres przechowywania danych i sprawdź, czy katalog z modelami i projektami jest nadal dostępny.

Otwórz „Modele…”, wybierz profil CPU, włącz „Pokaż więcej modeli rozpoznawania mowy” i wybierz Whisper tiny oraz „Bez instalacji LLM”. Wyłącz instalację Community-1 na potrzeby tego testu. Przygotuj i sprawdź modele, zamknij kreator, a następnie odłącz dostęp do Internetu. Dodaj syntetyczne nagranie `_internal/fixtures/selftest.wav` z podkatalogu wersji w miejscu instalacji, uruchom transkrypcję, otwórz wynik w Kontroli i wyeksportuj go. Jeśli testujesz redakcję LLM lub rozpoznawanie mówców, przygotuj także odpowiednie modele jeszcze przed odłączeniem.

Źródła, hasze i warunki poszczególnych dostawców opisuje [wykaz licencji](THIRD_PARTY.md).


## Sumy i wykaz składników kandydata

Zachowaj istniejący manifest z tego samego przebiegu, `SHA256SUMS.txt` dla
Windows lub `SHA256SUMS-macOS.txt` dla macOS. W katalogu pakietu porównaj
sumę EXE poleceniem `Get-FileHash -Algorithm SHA256 <plik>` albo zweryfikuj
pliki macOS poleceniem `shasum -a 256 -c SHA256SUMS-macOS.txt`.

Z czystego drzewa wskazanego przez `BUILD-COMMIT.txt` utwórz wykaz CycloneDX
1.5. Podaj katalog kandydata w `--candidate`, a wynik zapisz obok katalogu
pakietu.

```text
python tools/build_sbom.py windows-x64 ../sbom-windows.json --candidate ../windows-candidate
python tools/build_sbom.py macos-arm64 ../sbom-macos.json --candidate ../macos-candidate
```

Wykaz wiąże pliki z istniejącego manifestu z zapisanym SHA Git. Bez
`--candidate` opisuje przypięte wejścia budowy i udokumentowaną zawartość kół.
Pole `mv:delivery` rozróżnia dołączone pliki, zależności instalacyjne, składniki
używane do budowy i modele pobierane osobno. Sumy kół i archiwów dotyczą wejść
pobieranych od dostawców. Części wewnętrzne kół występują w zakresie ustalonym
w wykazie licencji i weryfikowalnym dla danego pliku koła.

Po skonfigurowaniu atestacji w docelowym repozytorium i jej utworzeniu przez
zaufany przebieg zweryfikuj ten sam plik EXE lub DMG poleceniem
`gh attestation verify <plik> --repo <właściciel>/<repo>`. Weryfikuj
wskazany workflow oraz SHA Git kandydata.
