import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import cli
import install_cli
import launch


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.env = patch.dict(os.environ, {'CLAUDE_ROUTER_HOME': str(self.home)})
        self.env.start()
        self.addCleanup(self.env.stop)

    def config(self, source='prompt'):
        (self.home / 'config.json').write_text(json.dumps({
            'claude': sys.executable, 'models': ['vendor/coder'], 'key_source': source}))

    @unittest.skipUnless(os.name == 'nt', 'Windows saved-key setup')
    def test_setup_saves_only_nonsecret_configuration(self):
        with patch.object(cli, 'discover_claude', return_value=sys.executable), \
             patch.object(cli.launch, 'main', return_value=0), \
             patch.object(cli.sys.stdin, 'isatty', return_value=True), \
             patch.object(cli, 'hidden_key', return_value='fake-private-key'), \
             patch.object(cli.windows_credentials, 'save_key') as save, \
             contextlib.redirect_stdout(io.StringIO()):
            code = cli.main(['setup', '--or-model', 'vendor/coder', '--save-key'])
        self.assertEqual(code, 0)
        data = (self.home / 'config.json').read_text()
        self.assertNotIn('fake-private-key', data)
        self.assertEqual(json.loads(data)['key_source'], 'credential-manager')
        self.assertEqual(save.call_args.args, ('fake-private-key',))

    def test_failed_preflight_does_not_prompt_or_save(self):
        with patch.object(cli, 'discover_claude', return_value=sys.executable), \
             patch.object(cli.launch, 'main', return_value=2), \
             patch.object(cli, 'hidden_key') as prompt, \
             patch.object(cli.windows_credentials, 'save_key') as save:
            code = cli.main(['setup', '--or-model', 'vendor/coder', '--save-key'])
        self.assertEqual(code, 2)
        prompt.assert_not_called()
        save.assert_not_called()
        self.assertFalse((self.home / 'config.json').exists())

    def test_start_passes_resume_and_key_provider_without_environment_mutation(self):
        self.config('credential-manager')
        original = dict(os.environ)
        with patch.object(cli.launch, 'main', return_value=7) as run:
            code = cli.main(['start', '--resume', 'session with spaces'])
        self.assertEqual(code, 7)
        self.assertEqual(run.call_args.args[0], ['--claude', sys.executable,
                         '--or-model', 'vendor/coder', '--', '--resume', 'session with spaces'])
        self.assertIs(run.call_args.kwargs['key_provider'], cli.windows_credentials.load_key)
        self.assertEqual(dict(os.environ), original)

    def test_check_never_reads_saved_key(self):
        self.config('credential-manager')
        with patch.object(cli.launch, 'main', return_value=0) as run, \
             patch.object(cli.windows_credentials, 'load_key') as read:
            self.assertEqual(cli.main(['check']), 0)
        self.assertIn('--check', run.call_args.args[0])
        self.assertNotIn('key_provider', run.call_args.kwargs)
        read.assert_not_called()

    def test_bad_configuration_fails_without_echoing_contents(self):
        (self.home / 'config.json').write_text('{"api_key":"do-not-print"}')
        output = io.StringIO()
        with contextlib.redirect_stderr(output):
            self.assertEqual(cli.main(['start']), 2)
        self.assertNotIn('do-not-print', output.getvalue())

    def test_discovery_unwraps_known_npm_layout_without_running_shim(self):
        shim = self.home / 'claude.cmd'
        shim.write_text('do not execute')
        native = self.home / 'node_modules/@anthropic-ai/claude-code/bin/claude.exe'
        native.parent.mkdir(parents=True)
        native.write_bytes(b'fake')
        with patch.object(cli.shutil, 'which', return_value=str(shim)):
            self.assertEqual(Path(cli.discover_claude()), native)

    @unittest.skipUnless(os.name == 'nt', 'Windows saved-key setup')
    def test_setup_cancellation_keeps_previous_config_and_removes_temp_file(self):
        self.config()
        before = (self.home / 'config.json').read_bytes()
        with patch.object(cli, 'discover_claude', return_value=sys.executable), \
             patch.object(cli.launch, 'main', return_value=0), \
             patch.object(cli, 'hidden_key', side_effect=KeyboardInterrupt), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['setup', '--or-model', 'vendor/other', '--save-key']), 130)
        self.assertEqual((self.home / 'config.json').read_bytes(), before)
        self.assertEqual(list(self.home.glob('.config-*')), [])

    def test_hidden_prompt_refuses_echo_fallback(self):
        import warnings
        def fallback(prompt):
            warnings.warn('Echo unavailable', launch.getpass.GetPassWarning)
            self.fail('Fallback continued after warning')
        with patch.object(launch.sys.stdin, 'isatty', return_value=True), \
             patch.object(launch.getpass, 'getpass', side_effect=fallback):
            with self.assertRaises(ValueError):
                launch.hidden_key()

    def test_launcher_checks_before_resolving_saved_key(self):
        with patch.object(launch, 'resolve_claude', return_value=sys.executable), \
             patch.object(launch, 'check_settings', side_effect=ValueError('blocked')), \
             contextlib.redirect_stderr(io.StringIO()):
            def forbidden():
                self.fail('Credential read before preflight')
            self.assertEqual(launch.main([], key_provider=forbidden), 2)


class CommandInstallTests(unittest.TestCase):
    @unittest.skipUnless(os.name == 'nt', 'Windows PATH registration')
    def test_semicolon_prefix_is_rejected_before_install_or_path_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp) / 'bad;prefix'
            with patch.object(install_cli, 'add_user_path') as register, \
                 contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                code = install_cli.main(['--prefix', str(prefix), '--add-path', '--no-setup'])
            self.assertEqual(code, 2)
            self.assertFalse(prefix.exists())
            register.assert_not_called()

    def test_installed_command_runs_from_another_directory_without_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp) / 'install with spaces'
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(install_cli.main(['--prefix', str(prefix), '--no-path', '--no-setup']), 0)
            command = prefix / 'bin' / ('claude-router.cmd' if os.name == 'nt' else 'claude-router')
            result = subprocess.run([str(command), '--help'], cwd=tmp, capture_output=True,
                                    text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('setup', result.stdout)
            marker = prefix / 'keep.txt'
            marker.write_text('keep')
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(install_cli.main(['--prefix', str(prefix), '--no-path', '--no-setup']), 2)
            self.assertEqual(marker.read_text(), 'keep')
