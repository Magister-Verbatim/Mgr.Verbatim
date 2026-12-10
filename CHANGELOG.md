# Historia wydań

## 0.7.2

- Dodano zmianę nazwy projektu wraz z jego folderem w katalogu danych aplikacji. Tworzenie i zmiana nazwy sprawdzają zajętość nazwy.
- Przycisk „Wyświetl instrukcję” jest dostępny w nagłówku wszystkich kart.

## 0.7.1

- Domyślnie wyłączony zapis szkicu w panelu HTML, świadome wczytywanie i usuwanie szkiców oraz opis prywatności eksportu.
- Kontrola kolizji interpunkcji w automatycznej redakcji, ostrzeżenia o jakości małych modeli ASR i uporządkowanie metadanych DOCX.
- Prywatny kanał zgłoszeń, dokładniejsza diagnostyka Zapory Windows i sprawdzanie oryginału łatki faster-whisper.
- Aktualizacja filelock w pakiecie Windows, przypięte sumy kół macOS, deterministyczny wykaz składników i rozróżnienie kandydatów CI według SHA.
- Sprawdzenie i diagnostyka MSI bezpośrednio przed próbą instalacji na runnerze Windows.

## 0.7.0

- Początek linii 0.7 w nowym repozytorium. Podstawą jest stan projektu 0.6.1.
- Budowa i próby instalacji online na Windows x64 i macOS arm64, ze wspólnym syntetycznym testem transkrypcji i eksportu.
- Uporządkowano metadane wydania, instrukcje, sumy kontrolne i plik cytowania.

### Wcześniejszy projekt

## 0.6.1

- Na Windows aplikacja rozpoznaje domyślny folder danych swojego użytkownika po wcześniejszych autotestach i pamięci podręcznej czcionek. Ponowne uruchomienie zachowuje te pliki.

- W instalatorze Windows można wybrać CPU, GPU z wymaganą obsługą CUDA albo tryb automatyczny. Po błędzie pobierania CUDA tryb automatyczny przechodzi na CPU, a tryb GPU zatrzymuje instalację i podaje przyczynę.
- Instalator online dla Apple Silicon pobiera Pythona od Astral, biblioteki z PyPI oraz FFmpeg i ffprobe od Jellyfin. Biblioteki FFmpeg odtwarzacza pobiera z PyPI. Instalator weryfikuje sumy SHA-256.
- Na macOS proces roboczy blokuje połączenia IP, a redakcja LLM korzysta z prywatnego gniazda Unix. Poprawiono pakowanie zależności SciPy i stopki Worda.
- Uzupełniono noty i źródła macOS. Ograniczono dołączane składniki Qt i usunięto dane przykładowe nieużywane przez aplikację.
- Odtwarzacz używa zaktualizowanego FFmpeg. Na Windows aktualizacja obejmuje całe Qt, a na macOS biblioteki FFmpeg zgodne z Sonomą.

## 0.6.0

- Wspólny kod i katalog modeli dla Windows oraz macOS 14 lub nowszego na Apple Silicon.
- Pakiet macOS z obliczeniami na CPU i opcjonalną redakcją LLM przy użyciu Apple Metal.
- Osobne paczki dla Windows x64 i macOS arm64. GitHub Actions tworzy obraz DMG dla Maca po pomyślnym teście aplikacji.

## 0.5.0

- Lokalna transkrypcja nagrań na Windows 10 i 11 x64, z opcjonalnym rozpoznawaniem mówców i redakcją LLM.
- Projekty i kolejka nagrań oraz wskazówki między etapami pracy.
- Ręczna kontrola tekstu, zmiana nazw rozmówców i odsłuch z regulacją prędkości.
- Eksport DOCX z zakresem potwierdzonego odsłuchu oraz osobne kopie poprawek i dane diagnostyczne.
