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
        self.env = patch.dict(os.environ, {'CLAUDE_ROUTER_HOME': str(self.home),
                                          'CLAUDE_CONFIG_DIR': str(self.home / 'profile')})
        self.env.start()
        self.addCleanup(self.env.stop)
        repair = patch.object(cli, 'offer_base_url_repair')
        repair.start()
        self.addCleanup(repair.stop)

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

    def test_version_identifies_runtime_without_configuration_access(self):
        output = io.StringIO()
        with patch.object(cli, 'load_config', side_effect=AssertionError('must not read config')), \
             contextlib.redirect_stdout(output):
            self.assertEqual(cli.main(['version']), 0)
        self.assertEqual(output.getvalue().strip(), 'claude-open-router 0.1.0')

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


class SettingsRepairTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.project = self.root / 'project'
        self.project.mkdir()
        self.profile = self.root / 'profile'
        self.profile.mkdir()
        self.settings = self.root / '.claude/settings.local.json'
        self.settings.parent.mkdir()
        self.original = {'env': {'ANTHROPIC_BASE_URL': 'private-endpoint', 'OTHER': 'keep'},
                         'permissions': {'allow': ['Read']}}
        self.settings.write_text(json.dumps(self.original))
        # Repair tests must never traverse the real user/profile ancestors.
        paths = patch.object(launch, 'user_settings_paths', return_value=[self.settings])
        paths.start()
        self.addCleanup(paths.stop)

    def test_setup_repairs_before_preflight_without_key_access(self):
        def preflight(args):
            self.assertNotIn('ANTHROPIC_BASE_URL', json.loads(self.settings.read_text())['env'])
            self.assertIn('--check', args)
            return 0
        with patch.object(cli, 'discover_claude', return_value=sys.executable), \
             patch.object(cli.launch, 'main', side_effect=preflight), \
             patch.object(cli.sys.stdin, 'isatty', return_value=True), \
             patch.object(cli, 'config_home', return_value=self.root / 'router'), \
             patch('builtins.input', return_value='y'), \
             patch.object(cli, 'hidden_key', side_effect=AssertionError('Must not request key')), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['setup', '--or-model', 'vendor/coder', '--no-save-key']), 0)
        self.assertTrue((self.root / 'router/config.json').is_file())

    def test_confirmed_repair_removes_only_override_from_parent_settings(self):
        output = io.StringIO()
        with patch.object(cli.sys.stdin, 'isatty', return_value=True), \
             patch('builtins.input', return_value='y'), contextlib.redirect_stdout(output):
            cli.offer_base_url_repair(self.project, self.profile)
        self.assertEqual(json.loads(self.settings.read_text()),
                         {'env': {'OTHER': 'keep'}, 'permissions': {'allow': ['Read']}})
        self.assertNotIn('private-endpoint', output.getvalue())
        self.assertIn(str(self.settings), output.getvalue())

    def test_declining_or_noninteractive_keeps_original_bytes(self):
        raw = self.settings.read_bytes()
        for interactive in (True, False):
            with self.subTest(interactive=interactive), \
                 patch.object(cli.sys.stdin, 'isatty', return_value=interactive), \
                 patch('builtins.input', return_value='n'), contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(ValueError):
                    cli.offer_base_url_repair(self.project, self.profile)
            self.assertEqual(self.settings.read_bytes(), raw)

    def test_duplicate_keys_fail_without_mutation(self):
        raw = b'{"env":{"ANTHROPIC_BASE_URL":"one","ANTHROPIC_BASE_URL":"two"}}'
        self.settings.write_bytes(raw)
        with self.assertRaises(ValueError):
            cli.offer_base_url_repair(self.project, self.profile)
        self.assertEqual(self.settings.read_bytes(), raw)

    def test_concurrent_settings_edit_is_not_overwritten(self):
        changed = b'{"env":{"ANTHROPIC_BASE_URL":"changed"},"new":true}'
        def confirm(prompt):
            self.settings.write_bytes(changed)
            return 'y'
        with patch.object(cli.sys.stdin, 'isatty', return_value=True), \
             patch('builtins.input', side_effect=confirm), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(ValueError):
                cli.offer_base_url_repair(self.project, self.profile)
        self.assertEqual(self.settings.read_bytes(), changed)

    @unittest.skipUnless(os.name == 'nt', 'Windows ACL protection')
    def test_acl_failure_happens_before_settings_bytes_are_written(self):
        raw = self.settings.read_bytes()
        def refuse(path, temporary):
            self.assertEqual(Path(temporary).read_bytes(), b'')
            raise ValueError('Cannot protect replacement')
        with patch.object(cli, 'protect_settings_temp', side_effect=refuse):
            with self.assertRaises(ValueError):
                cli.replace_settings(self.settings, raw, b'{"env":{}}')
        self.assertEqual(self.settings.read_bytes(), raw)
        self.assertEqual(list(self.settings.parent.glob('.router-settings-*')), [])

    def test_managed_file_is_not_a_repair_candidate(self):
        self.settings.write_text('{"env":{}}')
        managed = self.profile / 'managed-settings.json'
        managed.write_text(json.dumps(self.original))
        with patch('builtins.input', side_effect=AssertionError('Must not prompt for managed settings')):
            cli.offer_base_url_repair(self.project, self.profile)
        self.assertEqual(json.loads(managed.read_text()), self.original)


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
