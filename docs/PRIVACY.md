# Dane lokalne i prywatność

Magister Verbatim przetwarza nagrania i tekst na komputerze użytkownika po przygotowaniu wybranych modeli. Nie jest usługą chmurowej transkrypcji. W procesie pobierania instalator i kreator kontaktują się jednak z dostawcami bibliotek, modeli i ich infrastrukturą. Dostawcy mogą widzieć zwykłe dane połączenia i uwierzytelnienia.

## Co jest przechowywane

- Projekty mogą zawierać lub wskazywać oryginalne nagrania, kopie robocze audio, ASR, dane mówców, poprawki, decyzje LLM i eksporty.
- Lokalne ustawienia, rejestry projektów, modele, kolejki i cache są w lokalizacji danych aplikacji lub wskazanych przez użytkownika katalogach. Domyślna lokalizacja to `%LOCALAPPDATA%\MagisterVerbatim` na Windows oraz `~/Library/Application Support/MagisterVerbatim` na macOS. Ustawienie `MAGISTER_VERBATIM_HOME` może ją zmienić.
- „Eksportuj dane projektu…” zapisuje lokalnie ZIP z ustawieniami, metadanymi i plikami wyników. Pakiet może zawierać nazwy nagrań, tekst rozmowy i fragmenty przekazane modelowi językowemu. Pliki audio pozostają poza archiwum.
- Dzienniki instalacji i odinstalowania mogą zawierać lokalne ścieżki oraz informacje o systemie. Pozostają do diagnostyki po sprzątnięciu dużych plików roboczych.

Lokalny LLM korzysta z pomocniczego serwera. Na Windows komunikacja odbywa się na interfejsie pętli zwrotnej, a na macOS przez gniazdo Unix w prywatnym katalogu. Treść wywiadu nie jest wysyłana do zewnętrznego API LLM w dostarczonym przepływie aplikacji. Komputer, konto użytkownika, dostęp innych programów do plików i ewentualna synchronizacja katalogów pozostają poza tą granicą.

Na Windows warunkiem przetwarzania w zainstalowanej aplikacji są reguły zapory. Na macOS profil systemowy blokuje dostęp do sieci IP procesowi roboczemu i jego narzędziom. Kreator modeli uruchamia się osobno, aby pobierać modele. Próbne uruchomienie serwera LLM w kreatorze także podlega profilowi systemowemu.

## Tokeny i udostępnianie

Gdy wybierzesz bramkowany model, kreator może poprosić o token odczytu Hugging Face. Służy on do pobrania modelu z konta użytkownika; nie dołączaj go do zgłoszeń ani projektów przeznaczonych do publikacji.

Eksport zapisuje pliki na komputerze. Przed udostępnieniem sprawdź, co zawiera dany plik. W DOCX nazwa nagrania może pojawić się w tytule i metadanych. ZIP projektu może zawierać tekst rozmowy, nazwy nagrań i informacje przekazane modelowi językowemu.

Do zgłoszenia użyj w pierwszej kolejności „Zapisz raport techniczny (JSON)…”. Raport zawiera informacje o wersji, sprzęcie i przebiegu próby. Program pomija w nim nagranie, transkrypcję, nazwę pliku źródłowego i jego ścieżkę. Przed udostępnieniem sprawdź raport i wszystkie inne załączniki. Do publicznych zgłoszeń używaj materiałów syntetycznych. [Pomoc przy zgłoszeniu](../SUPPORT.md#problem-w-działającej-aplikacji)

Panel `05_KONTROLA.html` zawiera pełną ścieżkę nagrania, treść wywiadu i identyfikatory projektu. Przed przekazaniem panelu innej osobie sprawdź, czy może otrzymać te informacje.

## Usuwanie i kopie

Wykluczenie wypowiedzi z eksportu nie kasuje jej źródła z projektu. Zwykłe odinstalowanie na Windows zachowuje dane w domyślnym zakresie. Na macOS przeniesienie aplikacji do Kosza pozostawia katalog danych i projekty na dysku. Oddzielna opcja trwałego usuwania obejmuje lokalizacje pokazane w dialogu; nie jest poleceniem skasowania wszystkich kopii, backupów czy plików w usługach synchronizacji.

Autozapis szkicu jest domyślnie wyłączony. Jeśli go włączysz, poprawki i uwagi zostają w profilu przeglądarki. Użyj „Usuń szkic z tej przeglądarki”, aby go usunąć i wyłączyć autozapis. Usunięcie projektu lub danych programu nie obejmuje szkiców. W starszych panelach wyczyść dane witryn w odpowiednim profilu przeglądarki. Kopie JSON i DOCX pobrane na dysk usuwa się osobno.

Zasady dostawców modeli i bibliotek są odrębne od tego opisu: [THIRD_PARTY.md](../THIRD_PARTY.md). Odpowiedzialność za podstawę przetwarzania i udostępnianie rzeczywistych wywiadów pozostaje po stronie użytkownika.
