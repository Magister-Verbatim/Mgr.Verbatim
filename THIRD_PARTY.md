# Zależności i licencje Magister Verbatim 0.7.2

Kod własny Magister Verbatim jest udostępniony na [licencji MIT](LICENSE). Zewnętrzne biblioteki, środowiska wykonawcze, modele i znaki towarowe zachowują swoje odrębne warunki. Instalatory Windows i macOS zawierają kod i noty oraz pobierają środowisko i biblioteki podczas instalacji. Na obu platformach wagi modeli pobiera osobno kreator „Modele…”.

Przed pobraniem instalator Windows pokazuje licencję MIT w dwóch językach i wykaz głównych składników. Przycisk **Zapisz wykaz i teksty licencji…** zapisuje ZIP z wykazem, tekstami licencji, notami dostawców i odnośnikami do źródeł. Lokalna budowa uzupełnia katalog zainstalowanej wersji o noty z pobranych kół i licencję z archiwum CPython. [Informacje wyświetlane przed instalacją](installer/DEPENDENCIES.txt)

| Plik | Zakres |
|---|---|
| [Pobrania i licencje](docs/DEPENDENCIES.md) | Przypięte archiwa i koła instalatora, warunkowy Visual C++ Redistributable oraz każdy plik oferowany przez kreator modeli. Odsyłacze „Pobranie” odpowiadają adresom w skryptach i blokadach. |
| [Składniki pośrednie](docs/BUNDLED_COMPONENTS.json) | Zagnieżdżone biblioteki, narzędzia, zasoby i części środowiska. Pole evidence określa, w jakim zakresie potwierdzono daną pozycję. |
| [Blokada Windows](resources/windows-dependencies.lock.json) i [blokada modeli](resources/models.lock.json) | Adresy używane przez program, wersje, sumy SHA-256 lub identyfikatory Git blob. |
| [Deklaracje licencji kół](resources/windows-wheel-licenses.json) i [teksty oraz noty](resources/licenses) | Licencje, prawa autorskie i odrębne warunki. Zainstalowany program ma kopie w katalogu `_internal/resources/licenses` uruchamianej wersji. |

## Biblioteki i narzędzia Windows

| Komponent | Warunki i pochodzenie |
|---|---|
| CPython 3.12.16 | Licencje PSF i dołączone warunki składników. Archiwum Windows od [Astral python-build-standalone](https://github.com/astral-sh/python-build-standalone/releases/tag/20261026), kod interpretera w [CPython](https://github.com/python/cpython/tree/v3.12.16). |
| SQLite 3.53.1 | Składnik przypiętego środowiska CPython używanego podczas lokalnej budowy. Kod SQLite jest w domenie publicznej. [Oświadczenie SQLite](https://sqlite.org/copyright.html) |
| PySide6, Shiboken i Qt 6.12.1 | W tym wydaniu używane biblioteki Qt są ładowane dynamicznie na warunkach LGPLv3. Tekst LGPL oraz osobny wykaz Qt Multimedia i jego FFmpeg są w [resources/licenses](resources/licenses). Zachowujesz prawa do modyfikacji i wymiany składników objętych LGPL oraz do inżynierii odwrotnej w celu debugowania własnych modyfikacji. [Źródła Qt 6.12.1](https://download.qt.io/archive/qt/6.12/6.12.1/single/), [Kod PySide6 i Shiboken](https://code.qt.io/cgit/pyside/pyside-setup.git/tree/?h=v6.12.1), [Licencjonowanie Qt for Python](https://doc.qt.io/qtforpython-6/licenses.html) |
| Samodzielny FFmpeg | Pobierana jest kompilacja LGPL z opcją `--enable-version3`, przypięta do `n8.1.3-27-g8dca1586f4`. To odrębna kopia od FFmpeg w Qt Multimedia. Wykaz źródeł i kompilacji zawiera [DECODER-SOURCES.txt](resources/licenses/DECODER-SOURCES.txt). [Zasady FFmpeg](https://ffmpeg.org/legal.html) |
| llama.cpp b11815 | MIT. Windows CPU i CUDA, oraz archiwum wykonawcze CUDA, pochodzą z [wydania projektu ggml-org](https://github.com/ggml-org/llama.cpp/releases/tag/b11815). PyTorch i TorchAudio korzystają z CUDA 13.2. Whisper przez CTranslate2 korzysta z osobnego pakietu Nvidia cuBLAS 12 z PyPI. Składniki NVIDIA podlegają [warunkom CUDA](https://docs.nvidia.com/cuda/eula/). |
| Silniki i biblioteki Pythona | faster-whisper, CTranslate2, Whisper, Silero VAD, pyannote.audio i ONNX Runtime (MIT). NumPy, SciPy, PyTorch, torchaudio i SoundFile zawierają licencje BSD oraz odrębne noty. Transformers używa Apache-2.0, a libsndfile w SoundFile LGPL. [Blokada pobrań](resources/windows-dependencies.lock.json) zawiera pliki, wersje, odnośniki i sumy. Pobrania pochodzą z PyPI lub [repozytorium PyTorch](https://download.pytorch.org/whl/cu132/). |
| PyInstaller | GPL z wyjątkiem dla generowanych aplikacji oraz teksty licencji składników. Stosowany przy lokalnej budowie. [Wyjątek PyInstaller](https://pyinstaller.org/en/stable/license.html) |
| Microsoft, Intel i NVIDIA | Własne warunki producentów dla obecnych w oryginalnych pakietach środowisk wykonawczych i bibliotek natywnych. Przy instalacji używane są oryginalne paczki producentów. Jeśli system wymaga uzupełnienia Visual C++ Runtime, instalator otwiera podpisany oryginalny instalator Microsoft. [Visual C++ Redistributable](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) |

## Biblioteki i narzędzia macOS

Instalator arm64 pobiera CPython od Astral, koła Pythona z PyPI i samodzielne programy FFmpeg oraz ffprobe z wydania Jellyfin FFmpeg 8.1.3-2 (GPL). Dla Qt Multimedia 6.9.3 pobiera biblioteki FFmpeg 7.1.5 (LGPL) z oficjalnego koła PySide6 Addons 6.11.3. Standardowa dystrybucja Qt 6.9.3 jest objęta komunikatem o CVE-2026-8461. Podmiana FFmpeg odpowiada zaleceniu Qt. Test `macos_smoke.py` na macOS 15 potwierdza załadowanie FFmpeg 7.1.5. Przypięte pobrania są weryfikowane SHA-256. [Komunikat Qt](https://www.qt.io/blog/security-advisory-cve-2026-8461) DMG zawiera zbudowany ze źródeł llama.cpp b11815 z obsługą Metal i noty licencyjne. [Noty macOS](packaging/macos/THIRD-PARTY.txt)

## Modele na obu platformach

Rewizje i adresy konkretnych pobieranych plików zawiera [rejestr modeli](resources/models.lock.json). Licencje i atrybucje dla każdej odmiany są w [resources/licenses/models](resources/licenses/models).

| Opcja programu | Licencja i źródło |
|---|---|
| Whisper tiny, base, small, medium, large v2, large v3 i large v3 turbo | MIT. Modele [OpenAI Whisper](https://github.com/openai/whisper), konwersje [Systran](https://huggingface.co/Systran/models) i [Mobius Labs](https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo). |
| Wav2Vec2 Polish | Apache 2.0. [Model Jonatasa Grosmana dostrojony z Meta XLSR-53](https://huggingface.co/jonatasgrosman/wav2vec2-large-xlsr-53-polish). |
| pyannote Community-1 | CC BY 4.0. Opcjonalne rozpoznawanie mówców. Pobranie wymaga własnego konta, zaakceptowania warunków dostępu i tokena odczytu dla [repozytorium pyannote](https://huggingface.co/pyannote/speaker-diarization-community-1). |
| Bielik 11B v3 Q8, 11B v3 Q4_K_M i 4.5B v3 Q8 | Karty podają Apache-2.0. Regulamin SpeakLeash v1.1 dla Bielika 3 określa dostęp od 18 lat i zakazuje przetwarzania danych osobowych, także lokalnie. Przy wywiadzie zawierającym nazwisko i miejsce pracy wybierz transkrypcję bez LLM oraz ręczną korektę. Podanie takiego tekstu do Bielika w celu anonimizacji również wiąże się z przetwarzaniem danych. [Bielik 11B GGUF](https://huggingface.co/speakleash/Bielik-11B-v3.0-Instruct-GGUF), [Bielik 4.5B GGUF](https://huggingface.co/speakleash/Bielik-4.5B-v3.0-Instruct-GGUF), [regulamin SpeakLeash](https://www.bielik.ai/regulamin/) |
| Mistral 7B Instruct v0.3 Q4_K_M i Mistral NeMo 12B Instruct Q4_K_M | Apache 2.0. [Mistral 7B](https://huggingface.co/mistralai/Mistral-7B-Instruct-v0.3) i [Mistral NeMo](https://huggingface.co/mistralai/Mistral-Nemo-Instruct-2407). Pobierane warianty GGUF opublikował [bartowski](https://huggingface.co/bartowski). |
| Bez instalacji LLM | Transkrypcja jest dostępna bez modelu redakcji. |

Przy dystrybucji instalatorów zachowaj towarzyszące źródła i noty. Binaria FFmpeg dla macOS pochodzą bezpośrednio z serwerów dostawców podczas instalacji. [Pliki wydania macOS](docs/MACOS.md#zakres-prób)

Pełna MIT SYSTRAN towarzyszy adaptacji `generate_segments` z faster-whisper 1.2.1. Instalacja dodatkowo dostosowuje `audio.py` na komputerze użytkownika i zachowuje jego oryginał razem z notą. [Licencja SYSTRAN](resources/licenses/faster-whisper/LICENSE)

Magister Verbatim korzysta z nagrania użytkownika oraz własnej syntetycznej próbki autotestu. Wykaz składników pośrednich uwzględnia zasoby z pobrań Windows, w tym przykłady dostawców. Instalowane aplikacje pomijają przykładowe nagrania pyannote.audio, próbki i dodatkowe metryki AFM Matplotlib oraz zdjęcia demonstracyjne scikit-learn. [Noty składników budowanych lokalnie na Windows](resources/licenses/LOCAL-BUILD.txt)

Wspólny syntetyczny WAV do prób instalacji powstał w eSpeak NG 1.52.0 (GPL-3.0-or-later). Dołączono wynik syntezy. Narzędzie służy wyłącznie do generowania materiału testowego. [Pochodzenie nagrania](fixtures/README.md)
