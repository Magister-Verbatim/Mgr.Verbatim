#!/bin/sh
set -eu
umask 077

resources=$(CDPATH= cd "$(dirname "$0")" && pwd -P)
target_dir="$HOME/Applications"
case "${1:-}" in
    --test) [ "$#" -eq 2 ] || exit 2; target_dir=$2 ;;
    "") ;;
    *) exit 2 ;;
esac

fail() { printf 'Błąd instalacji: %s\n' "$1" >&2; exit "${2:-1}"; }
stage() {
    current_stage=$1
    printf '[%s] %s\n' "$(/bin/date -u '+%Y-%m-%dT%H:%M:%SZ')" "$current_stage"
}
verify() { printf '%s  %s\n' "$2" "$1" | /usr/bin/shasum -a 256 -c - >&2; }
download() {
    /usr/bin/curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
        --retry 2 --connect-timeout 20 --max-time 900 --output "$2" "$1"
}

lock="$target_dir/.magisterverbatim-install"
work="$lock/work"
marker="$lock/.workspace-format"
backup="$lock/previous.app"
target="$target_dir/MagisterVerbatim.app"
owns_lock=0
current_stage="Uruchomienie"
exists() { [ -e "$1" ] || [ -L "$1" ]; }
is_app() {
    [ -d "$1" ] && [ ! -L "$1" ] && [ "$(/usr/libexec/PlistBuddy -c 'Print CFBundleIdentifier' \
        "$1/Contents/Info.plist" 2>/dev/null)" = org.magisterverbatim.app ]
}
restore_previous() {
    exists "$backup" || return 0
    is_app "$backup" || { printf 'Nie rozpoznano kopii aplikacji: %s\n' "$backup" >&2; return 1; }
    if exists "$target"; then
        is_app "$target" || return 1
    else
        printf 'Przywracanie poprzedniej aplikacji z %s\n' "$backup"
        mv "$backup" "$target" || return 1
    fi
}
preserve_legacy_files() {
    # Old installers only used mkdir. An old shell may still own this directory.
    processes=$(/bin/ps -U "$(id -un)" -ww -o pid=,ppid=,command=) || fail "Nie można sprawdzić, czy poprzedni instalator nadal działa." "$?"
    if printf '%s\n' "$processes" | /usr/bin/awk -v self="$$" \
        '$1 != self && $2 != self && $3 ~ /(^|\/)sh$/ && /\.app\/+Contents\/+Resources\/+install\.sh([[:space:]]|$)/ {active=1} END {exit !active}'; then
        fail "Poprzedni instalator nadal działa. Poczekaj na jego zakończenie." 75
    fi
    restore_previous || fail "Nie udało się odzyskać poprzedniej aplikacji. Zachowano katalog roboczy."
    saved=''
    for entry in "$lock"/* "$lock"/.[!.]* "$lock"/..?*; do
        exists "$entry" || continue
        if [ -z "$saved" ]; then
            saved=$(/usr/bin/mktemp -d "$target_dir/.magisterverbatim-recovered.XXXXXXXX") || exit "$?"
            printf 'Pozostałości starszego instalatora zachowano w %s\n' "$saved"
        fi
        mv "$entry" "$saved/" || exit "$?"
    done
}
finish() {
    status=$1
    trap - EXIT
    if [ "$owns_lock" -eq 1 ]; then
        if ! { restore_previous && /bin/rm -rf -- "$work" "$backup" && /bin/rm -f -- "$marker" && rmdir "$lock"; }; then
            printf 'Nie ukończono sprzątania. Zachowano katalog %s\n' "$lock" >&2
            [ "$status" -ne 0 ] || status=1
        fi
    fi
    printf '[%s] Kod zakończenia: %s (%s)\n' "$(/bin/date -u '+%Y-%m-%dT%H:%M:%SZ')" "$status" "$current_stage"
    exit "$status"
}
trap 'finish "$?"' EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

stage "Sprawdzanie systemu i katalogu docelowego"
. "$resources/downloads.sh"
arch=$(/usr/bin/uname -m)
system=$(/usr/bin/sw_vers -productVersion)
printf 'macOS %s, architektura %s\nKatalog docelowy: %s\n' "$system" "$arch" "$target_dir"
[ "$arch" = arm64 ] || fail "Wymagany jest Mac z Apple Silicon."
[ "${system%%.*}" -ge 14 ] || fail "Wymagany jest macOS 14 Sonoma lub nowszy."
mkdir -p "$target_dir"
# FD 9 is shared with the short-lived helper and remains open in this shell.
exec 9<"$target_dir"
"$resources/../MacOS/InstallMagisterVerbatim" --lock-install-directory || {
    code=$?
    [ "$code" -ne 75 ] || fail "Inna instalacja Magister Verbatim nadal działa." "$code"
    fail "Nie można zablokować katalogu docelowego na czas instalacji." "$code"
}
if exists "$target" && ! is_app "$target"; then
    fail "W Aplikacjach istnieje inny plik o nazwie MagisterVerbatim.app."
fi
if ! mkdir "$lock" 2>/dev/null; then
    [ -d "$lock" ] && [ ! -L "$lock" ] && [ -O "$lock" ] || fail "Nie można bezpiecznie otworzyć katalogu roboczego instalacji."
    stage "Odzyskiwanie po przerwanej instalacji"
    if [ ! -L "$marker" ] && [ -f "$marker" ] && [ "$(cat "$marker")" = 'MagisterVerbatim workspace 2' ]; then
        restore_previous || fail "Nie udało się odzyskać poprzedniej aplikacji. Zachowano katalog roboczy."
        /bin/rm -rf -- "$work" "$backup"
    else
        preserve_legacy_files
    fi
fi
printf '%s\n' 'MagisterVerbatim workspace 2' > "$marker"
owns_lock=1
mkdir "$work"

stage "Pobieranie i weryfikacja FFmpeg oraz ffprobe z Jellyfin"
download "$FFMPEG_CLI_URL" "$work/ffmpeg.tar.xz" || fail "Nie udało się pobrać FFmpeg i ffprobe od Jellyfin." "$?"
verify "$work/ffmpeg.tar.xz" "$FFMPEG_CLI_SHA256" || fail "Suma kontrolna narzędzi FFmpeg jest nieprawidłowa." "$?"
stage "Pobieranie i weryfikacja bibliotek odtwarzacza z PyPI"
download "$QT_FFMPEG_WHEEL" "$work/qt-ffmpeg.whl" || fail "Nie udało się pobrać bibliotek FFmpeg dla odtwarzacza z PyPI." "$?"
verify "$work/qt-ffmpeg.whl" "$QT_FFMPEG_WHEEL_SHA256" || fail "Suma kontrolna bibliotek odtwarzacza jest nieprawidłowa." "$?"
stage "Pobieranie i weryfikacja Pythona z Astral"
download "$PYTHON_URL" "$work/python.tar.gz" || fail "Nie udało się pobrać środowiska Pythona." "$?"
verify "$work/python.tar.gz" "$PYTHON_SHA256" || fail "Suma kontrolna środowiska Pythona jest nieprawidłowa." "$?"

stage "Rozpakowywanie środowiska Pythona"
# Run the relocatable interpreter on its own until the app is ready to sign.
/usr/bin/tar -xzf "$work/python.tar.gz" -C "$work"
python="$work/python/bin/python3.12"
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1
unset PYTHONHOME PYTHONPATH
stage "Pierwsze uruchomienie pobranego Pythona"
if python_version=$("$python" -I -c 'import platform, sys; print("Interpreter:", sys.executable, file=sys.stderr); print(platform.python_version())'); then
    printf 'Python %s\n' "$python_version"
else
    status=$?
    printf 'Nie udało się uruchomić interpretera %s (kod %s).\n' "$python" "$status" >&2
    /usr/bin/codesign --verify --verbose=2 "$python" >&2 || :
    exit "$status"
fi
stage "Pobieranie i instalacja bibliotek z PyPI"
"$python" -m pip --isolated install --quiet --no-index --no-deps --only-binary=:all: --require-hashes \
    --no-cache-dir -r "$resources/runtime-wheels.txt" || fail "Nie udało się pobrać zweryfikowanych bibliotek." "$?"
stage "Przygotowywanie bibliotek odtwarzacza"
"$python" "$resources/prune_runtime.py" "$work/qt-ffmpeg.whl" || fail "Nie udało się przygotować bibliotek." "$?"

stage "Kopiowanie szablonu aplikacji"
app="$work/MagisterVerbatim.app"
/usr/bin/ditto "$resources/AppTemplate" "$app"
data="$app/Contents/Resources"
stage "Rozpakowywanie FFmpeg i ffprobe"
mkdir "$data/ffmpeg"
/usr/bin/tar -xJf "$work/ffmpeg.tar.xz" -C "$data/ffmpeg" ffmpeg ffprobe
stage "Przygotowywanie dekodera"
"$python" "$data/tools/patch_decoder_dependency.py" || fail "Nie udało się przygotować dekodera." "$?"
stage "Dołączanie gotowego środowiska Pythona do aplikacji"
/bin/cp "$work/python/lib/python3.12/LICENSE.txt" "$data/resources/licenses/CPython-$python_version-LICENSE.txt" \
    || fail "Brak tekstu licencji w pobranym środowisku Pythona." "$?"
mv "$work/python" "$data/python"
stage "Podpisywanie gotowej aplikacji"
/usr/bin/codesign --force --deep --sign - "$app" || fail "Nie udało się podpisać aplikacji." "$?"
stage "Sprawdzanie podpisu gotowej aplikacji"
/usr/bin/codesign --verify --deep --strict "$app" || fail "Nie udało się zweryfikować podpisu aplikacji." "$?"

stage "Zapisywanie aplikacji w folderze Aplikacje"
if [ -e "$target" ]; then mv "$target" "$backup"; fi
mv "$app" "$target"
