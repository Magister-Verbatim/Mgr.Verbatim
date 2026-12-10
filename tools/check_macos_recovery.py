"""Exercise macOS installer retries on private fixtures without downloading packages."""
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tempfile


def main(bundle):
    with tempfile.TemporaryDirectory(prefix='mv-recovery-') as tmp:
        base = Path(tmp).resolve()
        target_dir = base / 'Applications'
        target_dir.mkdir()
        # Run the production shell and the built lock helper with a deliberately invalid URL.
        resources = base / 'Fixture.app/Contents/Resources'
        resources.mkdir(parents=True)
        helper = resources.parent / 'MacOS/InstallMagisterVerbatim'
        helper.parent.mkdir()
        helper.symlink_to(bundle / 'Contents/MacOS/InstallMagisterVerbatim')
        script = resources / 'install.sh'
        shutil.copyfile(bundle / 'Contents/Resources/install.sh', script)
        (resources / 'downloads.sh').write_text("FFMPEG_CLI_URL='https://['\n")
        lock = target_dir / '.magisterverbatim-install'
        app = target_dir / 'MagisterVerbatim.app'

        def attempt(expected):
            result = subprocess.run(['/bin/sh', str(script), '--test', str(target_dir)],
                                    capture_output=True, text=True, timeout=30)
            log = result.stdout + result.stderr
            if result.returncode != expected or f'Kod zakończenia: {expected} (' not in log:
                raise RuntimeError(log)

        # The helper exits, but the live shell must keep its lock. When the shell
        # exits without cleanup, a subsequent run must be able to acquire it.
        with subprocess.Popen(['/bin/sh', '-c', 'exec 9<"$1"; "$2" --lock-install-directory || exit $?; '
                               'echo locked; read answer', 'lock-holder', str(target_dir), str(helper)],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as holder:
            assert holder.stdout.readline().strip() == 'locked'
            try:
                attempt(75)
                assert not lock.exists()
            finally:
                holder.kill()
                holder.wait(timeout=10)

        # A previous release may still be using an unmarked workspace.
        legacy_script = base / 'Legacy.app/Contents/Resources/install.sh'
        legacy_script.parent.mkdir(parents=True)
        legacy_script.write_text('echo ready; read answer\n')
        lock.mkdir()
        (lock / 'partial').touch()
        with subprocess.Popen(['/bin/sh', str(legacy_script)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              text=True) as legacy_shell:
            try:
                assert legacy_shell.stdout.readline().strip() == 'ready'
                attempt(75)
                assert (lock / 'partial').exists()
            finally:
                legacy_shell.kill()
                legacy_shell.wait(timeout=10)
        shutil.rmtree(lock)

        for legacy in (True, False):
            lock.mkdir()
            backup = lock / 'previous.app'
            (backup / 'Contents').mkdir(parents=True)
            (backup / 'Contents/Info.plist').write_bytes(plistlib.dumps({'CFBundleIdentifier': 'org.magisterverbatim.app'}))
            (backup / 'original').write_text('previous version')
            if legacy:
                (lock / 'user-file').write_text('retain')
            else:
                (lock / '.workspace-format').write_text('MagisterVerbatim workspace 2\n')
                (lock / 'work').mkdir()
                (lock / 'work/partial-download').touch()
            attempt(3)  # curl's malformed URL, after recovery and before any network access
            assert (app / 'original').read_text() == 'previous version' and not lock.exists()
            shutil.rmtree(app)
        saved, = target_dir.glob('.magisterverbatim-recovered.*/user-file')
        assert saved.read_text() == 'retain'

        # A foreign directory at the destination must survive.
        app.mkdir()
        (app / 'keep').touch()
        attempt(1)
        assert (app / 'keep').is_file() and not lock.exists()
    print('PASS macOS installer contention, interrupted updates, cleanup and native exit codes')


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
