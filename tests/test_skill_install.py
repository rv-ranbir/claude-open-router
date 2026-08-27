import contextlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import install_skill

ROOT = Path(__file__).resolve().parents[1]


class SkillInstallTests(unittest.TestCase):
    def run_installer(self, *args, env=None, source=ROOT):
        return subprocess.run([sys.executable, str(source / 'install_skill.py'), *map(str, args)],
                              env=env, cwd=source, capture_output=True, text=True, timeout=10)

    def test_custom_install_is_self_contained_and_excludes_private_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            source = base / 'source'
            source.mkdir()
            for name in ('install_skill.py', 'SKILL.md', 'launch.py', 'router.py',
                         'README.md', 'VERIFICATION.md', 'models.example.json',
                         'cli.py', 'install_cli.py', 'windows_credentials.py'):
                if (ROOT / name).is_file():
                    shutil.copyfile(ROOT / name, source / name)
            (source / '.env').write_text('private-test-key')
            (source / 'models.local.json').write_text('private-model')
            result = self.run_installer('--skills-dir', base / 'skills with spaces', source=source)
            self.assertEqual(result.returncode, 0, result.stderr)
            installed = base / 'skills with spaces' / 'claude-open-router'
            self.assertEqual({p.name for p in installed.iterdir()}, {
                'install_skill.py', 'SKILL.md', 'launch.py', 'router.py',
                'README.md', 'VERIFICATION.md', 'models.example.json',
                'cli.py', 'install_cli.py', 'windows_credentials.py'})
            # Launch from a different cwd, using only installed files.
            result = subprocess.run([sys.executable, str(installed / 'launch.py'), '--help'],
                                    cwd=base, capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('--or-model', result.stdout)

    def test_target_respects_existing_profile_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            for target, variable in (('codex', 'CODEX_HOME'), ('claude', 'CLAUDE_CONFIG_DIR')):
                with self.subTest(target=target):
                    profile = Path(tmp) / target
                    profile.mkdir()
                    settings = profile / 'settings.json'
                    settings.write_text('unchanged')
                    env = dict(os.environ, **{variable: str(profile)})
                    result = self.run_installer('--target', target, env=env)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertTrue((profile / 'skills' / 'claude-open-router' / 'SKILL.md').is_file())
                    self.assertEqual(settings.read_text(), 'unchanged')

    def test_existing_install_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            installed = Path(tmp) / 'claude-open-router'
            installed.mkdir()
            marker = installed / 'SKILL.md'
            marker.write_text('user customization')
            result = self.run_installer('--skills-dir', tmp)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertEqual(marker.read_text(), 'user customization')
            self.assertEqual(list(installed.iterdir()), [marker])

    def test_write_failure_cleans_only_files_created_by_this_attempt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            marker = root / 'unrelated.txt'
            marker.write_text('keep')
            original_open = Path.open

            def fail_second_write(path, mode='r', *args, **kwargs):
                if mode == 'xb' and path.name == 'launch.py':
                    raise OSError('simulated disk failure')
                return original_open(path, mode, *args, **kwargs)

            with patch.object(Path, 'open', fail_second_write), contextlib.redirect_stderr(io.StringIO()):
                result = install_skill.main(['--skills-dir', str(root)])
            self.assertEqual(result, 2)
            self.assertFalse((root / 'claude-open-router').exists())
            self.assertEqual(marker.read_text(), 'keep')

    def test_missing_bundle_file_fails_before_creating_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            source = base / 'source'
            source.mkdir()
            if (ROOT / 'install_skill.py').is_file():
                shutil.copyfile(ROOT / 'install_skill.py', source / 'install_skill.py')
            result = self.run_installer('--skills-dir', base / 'skills', source=source)
            self.assertEqual(result.returncode, 2)
            self.assertIn('incomplete', result.stderr.lower())
            self.assertFalse((base / 'skills').exists())


if __name__ == '__main__':
    unittest.main()
