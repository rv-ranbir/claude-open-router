"""Install this portable skill without changing Claude settings or reading credentials."""

import argparse
import os
from pathlib import Path
import sys

NAME = 'claude-open-router'
BUNDLE = ('SKILL.md', 'launch.py', 'router.py', 'README.md', 'VERIFICATION.md',
          'models.example.json', 'LICENSE', 'install_skill.py', 'cli.py', 'install_cli.py',
          'windows_credentials.py')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    destination = parser.add_mutually_exclusive_group()
    destination.add_argument('--target', choices=('codex', 'claude'),
                             help='Personal skill location (default: codex)')
    destination.add_argument('--skills-dir', type=Path,
                             help='Custom skills parent directory; the skill name is appended')
    args = parser.parse_args(argv)
    script_root = Path(__file__).resolve().parent
    packaged = script_root / 'skills' / NAME
    source = packaged if packaged.is_dir() else script_root
    try:
        # An explicit list avoids copying local configuration, keys, caches or Git data.
        if any(not (source / name).is_file() or (source / name).is_symlink() for name in BUNDLE):
            print('Error: incomplete skill bundle; use the complete project or installed bundle.', file=sys.stderr)
            return 2
        contents = {name: (source / name).read_bytes() for name in BUNDLE}
        if args.skills_dir is not None:
            root = args.skills_dir.expanduser()
        else:
            target = args.target or 'codex'
            variable, default = (('CLAUDE_CONFIG_DIR', '.claude') if target == 'claude'
                                 else ('CODEX_HOME', '.codex'))
            root = Path(os.environ.get(variable) or Path.home() / default).expanduser() / 'skills'
        root = root.resolve()
        installed = root / NAME
        root.mkdir(parents=True, exist_ok=True)
        try:
            installed.mkdir()  # Exclusive creation: never merge or overwrite an installation.
        except FileExistsError:
            print('Error: skill destination already exists; keep it or move it aside before installing.',
                  file=sys.stderr)
            return 2
        created = []
        try:
            for name, content in contents.items():
                path = installed / name
                with path.open('xb') as output:
                    created.append(path)
                    output.write(content)
        except OSError:
            # Only remove files created by this attempt, never a pre-existing directory tree.
            for path in created:
                try:
                    path.unlink()
                except OSError:
                    pass
            try:
                installed.rmdir()
            except OSError:
                pass
            raise
        print('Installed skill at: ' + str(installed))
        print('Reload skills or start a new agent session to discover it.')
        print('No Claude settings changed, credentials read, or provider requests made.')
        return 0
    except OSError:
        print('Error: unable to install skill; check filesystem permissions and available space.', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
