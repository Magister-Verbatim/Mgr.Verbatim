# Budowa i testy Magister Verbatim 0.7.2 na Windows

Ta instrukcja jest przeznaczona dla osób, które przygotowują paczki ze źródeł lub sprawdzają wydanie. Jeśli instalujesz gotowy program, zacznij od [instrukcji instalacji](README.md#3-instalacja-i-ponowna-instalacja).

- [Zbuduj program ze źródeł](#z-wydania-źródłowego) lub [przygotuj instalator EXE](#budowa-instalatora-exe).
- [Sprawdź pakiet instalacyjny](#test-pakietu-przygotowanego-lokalnie) i [działanie po instalacji](#test-po-instalacji).
- [Zweryfikuj sumy i wykaz składników](#sumy-i-wykaz-składników-kandydata).
- [Zbuduj pakiet dla Apple Silicon](docs/MACOS.md#budowa-na-apple-silicon).

Do budowy użyj Windows 10 lub 11 x64 z procesorem obsługującym AVX2. Zalecamy 16 GB RAM, dostęp do Internetu i krótki katalog roboczy, np. `C:\mv-build`. Skrypty korzystają z Windows PowerShell 5.1, .NET Framework 4.8, systemowych `curl.exe` i `tar.exe`. Pakiet możesz przygotować na zwykłym koncie. Instalacja systemowa wymaga uprawnień administratora.

Zarezerwuj około 40 GB na pobrane archiwa, środowisko budowy, tymczasowe pliki instalacyjne i kopię programu w miejscu instalacji. Po sprzątnięciu plików roboczych aplikacja zajmuje kilka GB. Na modele i materiały potrzebujesz osobnego miejsca.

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

EXE jest instalatorem online dla użytkownika. Pobiera przypięte pakiety i przygotowuje z nich pakiet Windows Installer (MSI) oraz pliki CAB z jego zawartością. Kompilację EXE wykonuje kompilator C# z .NET Framework 4.8. Na Windows x64 z Pythonem 3.12 przejdź w PowerShell do katalogu ze źródłami i wykonaj polecenie:

```powershell
python .\tools\build_online_setup.py ..\release-assets
```

W sąsiednim katalogu `release-assets` znajdziesz EXE, kopie archiwów źródeł i licencji osadzonych w EXE oraz `SHA256SUMS.txt`. GitHub Actions umieszcza te pliki w artefakcie **Magister-Verbatim-Windows-x64-<SHA Git>** workflow **Windows source and installer integrity**.

Aby przygotować samą aplikację z wcześniej uzupełnionym środowiskiem, uruchom `python .\tools\build_release.py --application-only`. Budowa porównuje skompilowane moduły graficzne i procesu roboczego ze źródłami. Polecenie bez `--application-only` tworzy również MSI i CAB. Przypięte wejścia i środowisko przygotujesz poleceniem z poprzedniej sekcji.

Środowisko budowy obsługuje głęboko zagnieżdżone koła Pythona na domyślnych ustawieniach Windows. W `_internal/resources/licenses/<składnik>/` plik `wheel-notices.zip` zawiera teksty licencji z kół, a `source-notices.zip` archiwizuje drzewa licencji z repozytorium. Oba archiwa zachowują oryginalne ścieżki wewnętrzne. Plik `_internal/resources/licenses/components.json` wskazuje archiwa i pozostałe teksty licencji.

Program sprząta własny katalog roboczy i znane zależności po udanej instalacji. Zachowuje dzienniki w `%LOCALAPPDATA%\MagisterVerbatimSetup\logs\install-<identyfikator>`. Po błędzie lub anulowaniu pozostawia pliki potrzebne do diagnostyki i ponowienia próby. Tryby przygotowania zachowują środowisko budowy, pobrane pliki i wynik. [Postęp instalacji i dzienniki](SUPPORT.md#problem-z-instalacją) · [Instalacja i odinstalowanie](README.md#3-instalacja-i-ponowna-instalacja)

## Test pakietu przygotowanego lokalnie

Po budowie w trybie PrepareOnly zachowaj plik MSI i wszystkie pliki CAB w tym samym katalogu. Zainstaluj wymagane środowisko Visual C++, jeżeli nie jest jeszcze dostępne na stanowisku. Sam pakiet MSI/CAB można uruchomić bez połączenia z Internetem. Model potrzebny do transkrypcji przygotuj wcześniej w oknie „Modele…”.

## Test po instalacji

W GitHub Actions przebiegi dla `main` i przebiegi ręczne budują instalatory
z commita wskazanego w `BUILD-COMMIT.txt`. Końcowe artefakty kandydatów mają SHA w nazwie i są udostępniane przez CI tylko dla przebiegów z `main`. W przebiegu ręcznym wybierz ref
i sprawdź jego SHA. Artefakt `windows-test-candidate-*` jest wejściem do prób.
Artefakt **Magister-Verbatim-Windows-x64-<SHA Git>** jest dostępny po sprawdzeniu
osadzonych archiwów, przygotowaniu MSI/CAB, instalacji i teście CPU.
Jeśli publikujesz paczki obu platform z jednego wydania, porównaj SHA w ich
plikach `BUILD-COMMIT.txt` z commitem wskazywanym przez tag wydania. Dołącz
sumy kontrolne z tych samych przebiegów.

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
