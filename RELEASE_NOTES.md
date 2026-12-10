# Magister Verbatim 0.7.2

Magister Verbatim służy do lokalnej transkrypcji wywiadów, ręcznej korekty tekstu i eksportu do Worda. Wersja 0.7.2 to pierwsze publiczne wydanie przedpremierowe, przeznaczone do testów funkcjonalnych.

## Zmiany w wydaniu

- „Zmień nazwę projektu…” zmienia nazwę projektu i jego folderu w katalogu danych aplikacji. Nagrania źródłowe i zapisane wyniki pozostają w dotychczasowych lokalizacjach. Program sprawdza zajętość nazwy przy tworzeniu i zmianie nazwy projektu.
- „Wyświetl instrukcję” jest dostępne w nagłówku każdej karty, obok „Modele…” i „Zamknij”.

## Pobranie i instalacja

W sekcji **Assets** na [stronie wydania 0.7.2](https://github.com/Magister-Verbatim/Mgr.Verbatim/releases/tag/v0.7.2) pobierz instalator i odpowiadający mu plik sum kontrolnych. Jeśli obliczona suma różni się od podanej w pliku, pobierz instalator ponownie z oficjalnej strony wydania.

| System | Instalator | Plik z sumą SHA-256 |
| --- | --- | --- |
| Windows 10 lub 11 x64, procesor z AVX2 | `Magister-Verbatim-0.7.2-Setup-x64.exe` | `SHA256SUMS.txt` |
| macOS 14 Sonoma lub nowszy, Apple Silicon | `Magister-Verbatim-0.7.2-macOS-arm64-Setup.dmg` | `SHA256SUMS-macOS.txt` |

Na Windows instalacja wymaga uprawnień administratora. Windows może wyświetlić ostrzeżenie SmartScreen. Na macOS otwórz DMG i uruchom **Install Magister Verbatim**. Instalator i aplikacja macOS mają podpis ad hoc i nie przeszły notaryzacji Apple.

Internet jest potrzebny podczas instalacji i pierwszego pobrania modeli. Potem możesz pracować offline. Przy aktualizacji zamknij aplikację, zrób kopię ważnych projektów i po instalacji sprawdź konfigurację w „Modele…”. [Instrukcja Windows i macOS](README.md#3-instalacja-i-ponowna-instalacja) · [Pierwsza transkrypcja](docs/USER_GUIDE.md#modele-i-transkrypcja)

## Zakres prób i uwagi

Instrukcje techniczne opisują, co sprawdzają automatyczne próby instalacji i działania programu oraz które próby wymagają własnego stanowiska. Szczegóły zależności odtwarzacza, w tym wersje Qt i FFmpeg związane z poprawką opisaną w komunikacie Qt o CVE-2026-8461, znajdują się w wykazie komponentów. [Próby Windows](BUILDING.md#test-po-instalacji) · [Próby macOS](docs/MACOS.md#zakres-prób) · [Wykaz komponentów](THIRD_PARTY.md)

Uwagi do testów zgłaszaj w [Issues](https://github.com/Magister-Verbatim/Mgr.Verbatim/issues). Podaj system, wersję programu, komunikat i kroki odtworzenia. Do zgłoszeń używaj przykładów syntetycznych. [Pomoc i przygotowanie raportu](SUPPORT.md)
