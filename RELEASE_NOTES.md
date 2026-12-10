# Magister Verbatim 0.7.2

*on the record, off the cloud*

Wersja 0.7.2 ułatwia organizację projektów i dostęp do instrukcji. Odczytuje projekty zapisane we wcześniejszych wersjach i korzysta z tej samej kompilacji silnika. [Pełne wymagania i instalacja](README.md)

## Zmiany w wydaniu

- Przycisk „Zmień nazwę projektu…” zmienia nazwę projektu i całego jego folderu w katalogu danych aplikacji. Program sprawdza zajętość nazwy przy tworzeniu i zmianie nazwy. Zapisane wyniki prób i nagrania są dostępne pod dotychczasowymi ścieżkami.
- Przycisk „Wyświetl instrukcję” jest dostępny z każdej karty w nagłówku, obok „Modele…” i „Zamknij”.

## Windows

Wymagany jest Windows 10 lub 11 x64 i procesor z AVX2. Zalecamy 16 GB RAM. Instalator online wymaga Internetu i uprawnień administratora. Na czas instalacji zarezerwuj około 40 GB wolnego miejsca.

Wybierz **Tylko CPU**, aby pominąć pobieranie CUDA. Jeśli potrzebujesz akceleracji NVIDIA, wybierz **GPU (wymaga CUDA)**. Po błędzie instalator wyświetli nazwę paczki, adres serwera źródłowego i przyczynę przerwania. Opcja **Automatycznie (CUDA lub CPU)** pozwala dokończyć instalację na CPU, gdy nie uda się pobrać paczki CUDA.

Zachowano odtwarzacz z 0.6.1. Windows używa Qt 6.12.1 z FFmpeg 9.0.2, a macOS bibliotek FFmpeg 7.1.5 zgodnych z Sonomą. Stan odziedziczony z 0.6.1 obejmuje poprawkę opisaną w [komunikacie Qt o CVE-2026-8461](https://www.qt.io/blog/security-advisory-cve-2026-8461).

Pobierz `Magister-Verbatim-0.7.2-Setup-x64.exe` i sprawdź jego sumę w `SHA256SUMS.txt`. Przy aktualizacji zamknij aplikację i użyj dotychczasowego folderu instalacji. W oknie „Modele…” ponownie sprawdź konfigurację. Zapisane wyniki i poprawki można otwierać w Kontroli. [Instrukcja Windows](README.md#3-instalacja-i-ponowna-instalacja)

## macOS

Instalator arm64 wymaga macOS 14 Sonoma lub nowszego i procesora Apple Silicon. Sprawdź sumę `Magister-Verbatim-0.7.2-macOS-arm64-Setup.dmg`, otwórz obraz i uruchom **Install Magister Verbatim**. Instalator pobierze zależności, w tym FFmpeg i ffprobe z wydania Jellyfin FFmpeg oraz biblioteki FFmpeg do odtwarzacza z PyPI. Rozpoznawanie mowy i mówców działa na CPU. Apple Metal może przyspieszyć redakcję LLM. Przy 8 GB pamięci możesz spróbować uruchomić Whisper tiny na CPU bez redakcji i diaryzacji, jeśli masz dość wolnej pamięci. [Instrukcja macOS](docs/MACOS.md)

Po instalacji programu i przygotowaniu modeli transkrypcję, kontrolę i eksport można sprawdzić w trybie offline.
