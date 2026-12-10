#!/bin/sh
set -u
umask 077

if [ "$#" -gt 1 ] || { [ "$#" -eq 1 ] && [ ! -f "$1" ]; }; then
    printf 'Użycie: /bin/sh "%s" [ścieżka-do-pliku.dmg]\n' "$0" >&2
    exit 2
fi

logs="$HOME/Library/Logs/MagisterVerbatim"
mkdir -p "$logs" || exit 1
report=$(/usr/bin/mktemp "$logs/diagnostyka.XXXXXXXX") || exit 1

check_app() {
    printf '\n=== %s ===\n' "$1"
    if [ ! -d "$2" ]; then
        printf 'Brak aplikacji w tej lokalizacji.\n'
        return
    fi
    if /usr/bin/xattr -p com.apple.quarantine "$2" >/dev/null 2>&1; then
        printf 'Atrybut kwarantanny: obecny\n'
    else
        printf 'Atrybut kwarantanny: niewidoczny\n'
    fi
    /usr/bin/codesign --verify --deep --strict --verbose=2 "$2" ||
        printf 'Weryfikacja integralności zwróciła kod %s.\n' "$?"
    if [ -x /usr/bin/syspolicy_check ]; then
        /usr/bin/syspolicy_check distribution "$2" ||
            printf 'Ocena dystrybucji zwróciła kod %s.\n' "$?"
    fi
}

printf 'Zbieram raport. Sprawdzenie aplikacji i zdarzeń systemowych może potrwać.\n'
{
    printf '=== System i czas próby ===\n'
    /bin/date '+%Y-%m-%d %H:%M:%S %z'
    /usr/bin/sw_vers
    /usr/bin/uname -m
    /bin/df -h "$HOME"

    if [ "$#" -eq 1 ]; then
        printf '\n=== SHA-256 pobranego DMG ===\n'
        /usr/bin/shasum -a 256 -- "$1" || printf 'Nie udało się obliczyć sumy kontrolnej.\n'
    fi

    mounted=0
    for volume in /Volumes/"Instalacja Magister Verbatim"*; do
        [ -d "$volume" ] || continue
        mounted=1
        check_app "Instalator na obrazie DMG" "$volume/Install Magister Verbatim.app"
    done
    if [ "$mounted" -eq 0 ]; then
        printf '\nNie znaleziono zamontowanego obrazu instalatora.\n'
    fi
    check_app "Zainstalowany Magister Verbatim" "$HOME/Applications/MagisterVerbatim.app"
    if [ -d "$HOME/Applications/.magisterverbatim-install" ]; then
        printf 'Katalog roboczy instalacji nadal istnieje.\n'
    fi

    printf '\n=== Dzienniki prób instalacji dostępne na tym koncie ===\n'
    found=0
    for entry in "$logs"/install.*; do
        [ -f "$entry" ] || continue
        found=1
        /usr/bin/stat -f '%Sm %N' -t '%Y-%m-%d %H:%M:%S %z' "$entry"
    done
    if [ "$found" -eq 0 ]; then
        printf 'Brak dzienników z instalatora z logowaniem.\n'
    fi

    printf '\n=== Zdarzenia macOS związane z pakietem z ostatnich 10 minut ===\n'
    /usr/bin/log show --last 10m --style compact --predicate \
        'process IN {"syspolicyd", "amfid", "taskgated", "taskgated-helper", "launchservicesd", "appleeventsd", "runningboardd"} AND (eventMessage CONTAINS[c] "MagisterVerbatim" OR eventMessage CONTAINS[c] "Magister Verbatim" OR eventMessage CONTAINS[c] "org.magisterverbatim")' |
        /usr/bin/tail -n 100
} > "$report" 2>&1 || exit 1
printf 'Raport zapisano w: %s\n' "$report"
