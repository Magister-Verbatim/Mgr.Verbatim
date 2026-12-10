# Mapa kodu

| Obszar | Pliki |
|---|---|
| Interfejs desktopowy i modele | `magister_verbatim/desktop.py`, `gui.py`, `prepare_gui.py`, `appearance.py` |
| Projekty, próby i pliki | `project_catalog.py`, `queue_state.py`, `projects.py`, `pipeline.py`, `checkpoints.py` |
| Audio i ASR | `audio.py`, `engines.py`, `asr_backends.py` |
| Łączenie i redakcja | `merge.py`, `cleaning.py`, `editing.py`, `fidelity.py` |
| Kontrola i projekcja sugestii | `review_*.py`, `resources/review.html`, `resources/review.js` |
| Eksport i audyt | `export.py`, `review_export.py`, `project_diagnostics.py`, `audit.py` |
| Instalator Windows | `installer/OnlineSetup.cs`, `InstallationWorkspace.cs`, `prepare_windows.ps1`, `FirewallAction.cs`, `firewall.ps1`, `maintenance_msi.ps1`, `msi_bootstrap.js` |
| Instalator macOS | `tools/build_macos.py`, `tools/build_macos_installer.py`, `packaging/macos/install.sh`, `magister_verbatim/macos_smoke.py`, `.github/workflows/macos.yml` |
| Przypięte pobrania i atrybucje | `resources/*lock.json`, `resources/windows-wheel-licenses.json`, `resources/licenses` |

Ścieżki modułów skrócono względem katalogu `magister_verbatim`. Punkty wejścia to `app_main.py`, `app_prepare.py` i `app_worker.py`.

Przepływ zadania obejmuje import audio, ASR, opcjonalnych mówców, połączenie, opcjonalną redakcję i eksport. Kontrola zapisuje osobną rewizję. ASR, sugestie i decyzje użytkownika pozostają rozdzielone.

Nazwane projekty zapisują listę nagrań w `named-projects` w danych aplikacji. Próby mają własne zapisy kolejek z sumą kontrolną, a wyniki poszczególnych etapów własne foldery. Ponowienie tworzy nową próbę. Eksport danych odczytuje zapisy prób i dołącza dostępne wyniki etapów.

Na Windows mały EXE zawiera źródła i dokumenty. Pobiera przypięte pakiety, lokalnie buduje aplikację oraz MSI/CAB i instaluje je. Uprzywilejowane czynności zapory uruchamia plik wykonywalny osadzony w tabeli MSI. Dostaje ścieżki aplikacji potrzebne do przypisania reguł. Udana instalacja sprząta własne zadanie. Opcja `--prepare-only` zachowuje wynik budowy do testów.

Na macOS budowa tworzy DMG z instalatorem online, szablonem aplikacji arm64 i silnikiem llama.cpp. Instalator weryfikuje przypięte pobrania, składa aplikację i umieszcza ją w `~/Applications`. Actions montuje DMG, wykonuje instalację próbną i sprawdza minimalną wersję systemu oraz działanie zainstalowanej aplikacji na danych syntetycznych. Na obu platformach modele przygotowuje się po instalacji.

## Lokalny serwer redakcji

Na Windows serwer LLM nasłuchuje na `127.0.0.1` na losowym porcie. Klucz
192-bitowy jest losowany dla instancji serwera, przekazywany w argumentach
procesu i obowiązuje do jego zakończenia. Procesy z odpowiednimi
uprawnieniami mogą odczytać argumenty. Na macOS klient łączy się z serwerem
przez gniazdo Unix w prywatnym katalogu z uprawnieniami `0700`.
