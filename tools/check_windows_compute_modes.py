"""Verify Windows installer mode selection and reporting without network access."""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import URLError

import prepare_windows as setup
from magister_verbatim import core, hardware


class ComputeModeChecks(unittest.TestCase):
    def run_setup(self, mode, failing=None, *, fatal=False):
        requests = set()

        def fetch(_cache, spec):
            requests.add(spec['file'])
            if spec['file'] == failing:
                raise setup.DownloadError('Package unavailable') from URLError(
                    socket.gaierror(11001, 'getaddrinfo failed')
                )

        output = StringIO()
        with TemporaryDirectory() as cache, redirect_stdout(output):
            with patch.object(setup.sys, 'argv', ['setup', cache, '--compute-mode', mode]), \
                    patch.object(setup, 'fetch', fetch), patch.object(setup, 'build') as build:
                if fatal:
                    with self.assertRaises(setup.DownloadError):
                        setup.main()
                else:
                    setup.main()
        return requests, output.getvalue(), build

    def test_explicit_cpu_skips_cuda_packages(self):
        requests, output, build = self.run_setup('cpu')
        cuda = {spec['file'] for spec in setup.LOCK['native'] + setup.LOCK['wheels'] if spec.get('cuda_only')}
        self.assertFalse(requests & cuda)
        self.assertTrue(all(spec['file'] in requests for spec in setup.LOCK['cpu_wheels']))
        self.assertNotIn('|cpu-fallback|', output)
        build.assert_called_once()
        self.assertTrue(build.call_args.kwargs['cpu_only'])

    def test_auto_falls_back_on_cuda_archive_or_wheel_failure(self):
        for failing in ('cudart-llama-bin-win-cuda-13.4-x64.zip', 'torch-2.13.0+cu132-cp312-cp312-win_amd64.whl'):
            with self.subTest(failing=failing):
                requests, output, build = self.run_setup('auto', failing)
                self.assertIn(f'|cpu-fallback|Pakiet {failing}', output)
                self.assertIn('adresu hosta (błąd 11001)', output)
                self.assertTrue(all(spec['file'] in requests for spec in setup.LOCK['cpu_wheels']))
                build.assert_called_once()
                self.assertTrue(build.call_args.kwargs['cpu_only'])
                self.assertFalse(any(spec.get('cuda_only') for group in build.call_args.args[2:] for spec in group))

    def test_explicit_gpu_reports_error_without_falling_back(self):
        failing = 'cudart-llama-bin-win-cuda-13.4-x64.zip'
        requests, output, build = self.run_setup('gpu', failing, fatal=True)
        self.assertIn(f'|download-error|Pakiet {failing} z github.com', output)
        self.assertIn('adresu hosta (błąd 11001)', output)
        self.assertNotIn('|cpu-fallback|', output)
        self.assertFalse(any(spec['file'] in requests for spec in setup.LOCK['cpu_wheels']))
        build.assert_not_called()

    def test_available_cuda_is_installed(self):
        for mode in ('auto', 'gpu'):
            with self.subTest(mode=mode):
                requests, output, build = self.run_setup(mode)
                self.assertEqual(requests, {spec['file'] for spec in setup.LOCK['native'] + setup.LOCK['wheels']})
                self.assertNotIn('|cpu-fallback|', output)
                build.assert_called_once()
                self.assertFalse(build.call_args.kwargs['cpu_only'])

    def test_required_package_failure_stops_automatic_mode(self):
        failing = setup.LOCK['native'][0]['file']
        _, output, build = self.run_setup('auto', failing, fatal=True)
        self.assertIn(f'|download-error|Pakiet {failing}', output)
        self.assertNotIn('|cpu-fallback|', output)
        build.assert_not_called()

    def test_cpu_wheel_failure_stops_cpu_installation(self):
        failing = setup.LOCK['cpu_wheels'][0]['file']
        _, output, build = self.run_setup('cpu', failing, fatal=True)
        self.assertIn(f'|download-error|Pakiet {failing}', output)
        build.assert_not_called()

    def test_saved_gpu_profile_after_reinstall(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            saved = {'hardware_profile': 'G16', 'model_root': str(root / 'models')}
            with patch.object(core, 'app_root', return_value=root), patch.object(core, 'home', return_value=root):
                core.save_settings(saved)
                self.assertEqual(core.settings(), saved)
                marker = root / 'cpu-only'
                marker.touch()
                self.assertEqual(core.settings(), dict(saved, hardware_profile='C16'))
                with self.assertRaises(core.AppError) as error:
                    hardware.preflight('G16', 'asr')
                self.assertEqual(error.exception.code, 'CUDA_NOT_INSTALLED')
                marker.unlink()
                self.assertEqual(core.settings(), saved)


if __name__ == '__main__':
    unittest.main()
