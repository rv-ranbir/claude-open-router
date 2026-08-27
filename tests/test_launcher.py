import json
import os
import signal
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import launch
from launch import build_child_env, load_models, check_settings


class LauncherTests(unittest.TestCase):
    def test_user_settings_enumeration_excludes_managed_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / 'project'
            profile = root / 'profile'
            paths = launch.user_settings_paths(project, profile)
            self.assertIn(profile / 'settings.json', paths)
            self.assertIn(root / '.claude/settings.local.json', paths)
            self.assertFalse(any(path.name == 'managed-settings.json' for path in paths))

    def test_same_profile_and_unrelated_environment_are_preserved(self):
        original = {'CLAUDE_CONFIG_DIR': '/existing/claude', 'PATH': '/bin',
                    'OPENROUTER_API_KEY': 'secret-key', 'CLAUDE_CODE_OAUTH_TOKEN': 'native-token'}
        child = build_child_env(original, 'http://127.0.0.1:1234', 'nonce', ['vendor/coder'])
        self.assertEqual(child['CLAUDE_CONFIG_DIR'], '/existing/claude')
        self.assertEqual(child['CLAUDE_CODE_OAUTH_TOKEN'], 'native-token')
        self.assertEqual(child['PATH'], '/bin')
        self.assertEqual(child['ANTHROPIC_BASE_URL'], 'http://127.0.0.1:1234')
        self.assertEqual(child['ANTHROPIC_CUSTOM_HEADERS'], 'x-local-router-token: nonce')
        self.assertNotIn('OPENROUTER_API_KEY', child)
        self.assertNotIn('ANTHROPIC_AUTH_TOKEN', child)
        self.assertEqual(original['OPENROUTER_API_KEY'], 'secret-key')
        self.assertNotIn('ANTHROPIC_BASE_URL', original)

    def test_custom_headers_are_preserved_but_router_header_cannot_be_injected(self):
        child = build_child_env({'ANTHROPIC_CUSTOM_HEADERS': 'X-Team: hello'},
                                'http://127.0.0.1:1234', 'nonce', [])
        self.assertEqual(child['ANTHROPIC_CUSTOM_HEADERS'], 'X-Team: hello\nx-local-router-token: nonce')
        for header in ('X-Local-Router-Token: override', 'Authorization: Bearer other', 'x-api-key: other'):
            with self.subTest(header=header), self.assertRaises(ValueError):
                build_child_env({'ANTHROPIC_CUSTOM_HEADERS': header}, 'http://127.0.0.1:1', 'nonce', [])

    def test_conflicting_environment_fails_without_printing_secrets(self):
        for key in ('ANTHROPIC_AUTH_TOKEN', 'ANTHROPIC_API_KEY', 'ANTHROPIC_BASE_URL',
                    'CLAUDE_CODE_USE_BEDROCK', 'CLAUDE_CODE_USE_VERTEX', 'CLAUDE_CODE_USE_FOUNDRY'):
            with self.subTest(key=key):
                with self.assertRaises(ValueError) as exc:
                    build_child_env({key: 'do-not-print'}, 'http://127.0.0.1:1', 'nonce', [])
                self.assertNotIn('do-not-print', str(exc.exception))
                self.assertIn(key, str(exc.exception))

    def test_one_honest_custom_picker_entry_and_discovery_are_configured(self):
        child = build_child_env({}, 'http://127.0.0.1:1', 'nonce', ['vendor/coder', 'other/coder'])
        self.assertEqual(child['ANTHROPIC_CUSTOM_MODEL_OPTION'], 'or/vendor/coder')
        self.assertEqual(child['ANTHROPIC_CUSTOM_MODEL_OPTION_NAME'], 'OpenRouter: vendor/coder')
        self.assertEqual(child['CLAUDE_CODE_ENABLE_GATEWAY_MODEL_DISCOVERY'], '1')
        self.assertNotIn('ANTHROPIC_MODEL', child)

    def test_model_file_validation_and_deduplication(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'models.json'
            path.write_text('{"models":["vendor/coder","other/coder"]}', encoding='utf-8')
            self.assertEqual(load_models(path, ['vendor/coder', 'third/coder']),
                             ['vendor/coder', 'other/coder', 'third/coder'])
            path.write_text('{"models":["or/vendor/coder"]}', encoding='utf-8')
            with self.assertRaises(ValueError):
                load_models(path, [])

    def test_settings_conflicts_are_detected_without_editing_or_exposing_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            config = base / 'config'
            config.mkdir()
            project = base / 'project'
            (project / '.claude').mkdir(parents=True)
            path = project / '.claude' / 'settings.local.json'
            data = '{"env":{"ANTHROPIC_AUTH_TOKEN":"do-not-print"}}'
            path.write_text(data, encoding='utf-8')
            with self.assertRaises(ValueError) as exc:
                check_settings(project, config)
            self.assertNotIn('do-not-print', str(exc.exception))
            self.assertEqual(path.read_text(encoding='utf-8'), data)
            path.write_text('{"permissions":{"allow":[]}}', encoding='utf-8')
            check_settings(project, config)
            (config / 'settings.json').write_text('{"apiKeyHelper":"private command"}', encoding='utf-8')
            with self.assertRaises(ValueError):
                check_settings(project, config)

    def test_settings_env_casing_cannot_restore_key_or_erase_router_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'settings.json'
            for name in ('openrouter_api_key', 'anthropic_custom_headers', 'anthropic_base_url'):
                with self.subTest(name=name):
                    path.write_text(json.dumps({'env': {name: ''}}), encoding='utf-8')
                    with self.assertRaises(ValueError):
                        check_settings(Path(tmp) / 'project', Path(tmp))

    def test_ctrl_c_does_not_terminate_a_child_that_handles_cancellation(self):
        previous = signal.getsignal(signal.SIGINT)

        class InteractiveChild:
            def wait(self):
                signal.getsignal(signal.SIGINT)(signal.SIGINT, None)
                return 0

        with patch.object(launch.subprocess, 'Popen', return_value=InteractiveChild()):
            self.assertEqual(launch.run_child(['claude'], {}), 0)
        self.assertIs(signal.getsignal(signal.SIGINT), previous)

    def test_launcher_preserves_cwd_args_and_shuts_down_router(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            config = project / 'profile'
            config.mkdir()
            fake = project / 'fake_claude.py'
            fake.write_text('''import http.client, json, os, sys
from urllib.parse import urlsplit
u = urlsplit(os.environ['ANTHROPIC_BASE_URL'])
c = http.client.HTTPConnection(u.hostname, u.port)
headers = dict(line.split(': ', 1) for line in os.environ['ANTHROPIC_CUSTOM_HEADERS'].splitlines())
c.request('GET', '/health', headers=headers)
r = c.getresponse()
record = {'args':sys.argv[1:], 'cwd':os.getcwd(), 'status':r.status,
          'profile':os.environ.get('CLAUDE_CONFIG_DIR'), 'port':u.port,
          'key_leaked':'OPENROUTER_API_KEY' in os.environ}
open('record.json','w').write(json.dumps(record))
r.read()
c.close()
sys.exit(7)
''', encoding='utf-8')
            env = {k: v for k, v in os.environ.items()
                   if not k.startswith(('ANTHROPIC_', 'CLAUDE_', 'OPENROUTER_'))}
            env.update({'OPENROUTER_API_KEY': 'private-test-key', 'CLAUDE_CONFIG_DIR': str(config)})
            launcher = Path(__file__).resolve().parents[1] / 'launch.py'
            result = subprocess.run([sys.executable, str(launcher), '--claude', sys.executable,
                                     '--or-model', 'vendor/coder', '--', str(fake),
                                     '--resume', 'a session with spaces'], cwd=project, env=env,
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 7, result.stderr)
            record = json.loads((project / 'record.json').read_text())
            self.assertEqual(record['args'], ['--resume', 'a session with spaces'])
            self.assertEqual(Path(record['cwd']), project)
            self.assertEqual(record['profile'], str(config))
            self.assertEqual(record['status'], 200)
            self.assertFalse(record['key_leaked'])
            self.assertNotIn('private-test-key', result.stdout + result.stderr)
            with socket.socket() as probe:
                probe.settimeout(1)
                self.assertNotEqual(probe.connect_ex(('127.0.0.1', record['port'])), 0)


if __name__ == '__main__':
    unittest.main()
