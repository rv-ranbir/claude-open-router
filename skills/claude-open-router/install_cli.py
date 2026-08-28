"""Install the claude-router command and offer interactive setup; no pip dependencies."""
import argparse
import ctypes
import os
from pathlib import Path
import shlex
import subprocess
import sys

from cli import config_home

FILES = ('cli.py', 'launch.py', 'router.py', 'windows_credentials.py', 'install_cli.py')


def add_user_path(directory):
    if os.name != 'nt':
        raise ValueError('Automatic PATH setup is Windows-only; add the bin directory to PATH yourself.')
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, 'Environment', 0,
                           winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE) as key:
        try:
            value, kind = winreg.QueryValueEx(key, 'Path')
        except FileNotFoundError:
            value, kind = '', winreg.REG_EXPAND_SZ
        if kind not in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
            raise ValueError('User PATH has an unsupported registry type; configure PATH manually.')
        normalize = lambda p: os.path.normcase(os.path.normpath(os.path.expandvars(p.strip().strip('"'))))
        if normalize(str(directory)) not in [normalize(p) for p in value.split(';') if p]:
            updated = value + (';' if value and not value.endswith(';') else '') + str(directory)
            winreg.SetValueEx(key, 'Path', 0, kind, updated)
    # Tell Explorer about the change; already-running terminals retain their PATH.
    user32 = ctypes.WinDLL('user32', use_last_error=True)
    send = user32.SendMessageTimeoutW
    send.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t,
                     ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_uint,
                     ctypes.POINTER(ctypes.c_size_t)]
    send.restype = ctypes.c_size_t
    result = ctypes.c_size_t()
    send(0xffff, 0x1a, 0, 'Environment', 2, 1000, ctypes.byref(result))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prefix', type=Path, help='Installation directory (default: router data directory/cli)')
    path = parser.add_mutually_exclusive_group()
    path.add_argument('--add-path', dest='add_path', action='store_true', help='Add command directory to Windows user PATH')
    path.add_argument('--no-path', dest='add_path', action='store_false', help='Do not change PATH')
    parser.set_defaults(add_path=None)
    parser.add_argument('--no-setup', action='store_true', help='Install only; run claude-router setup later')
    args = parser.parse_args(argv)
    try:
        if not sys.stdin.isatty() and (args.add_path is None or not args.no_setup):
            raise ValueError('Run installation in your terminal, or specify --no-setup and --add-path/--no-path.')
        prefix = (args.prefix or config_home() / 'cli').expanduser().resolve()
        if prefix.exists():
            raise ValueError('CLI installation already exists; move it aside before reinstalling.')
        bin_dir = prefix / 'bin'
        add_path = args.add_path
        if add_path is None:
            add_path = os.name == 'nt' and input('Add claude-router to your Windows user PATH? [Y/n]: ').lower() != 'n'
        if add_path and ';' in str(bin_dir):
            raise ValueError('PATH registration cannot use an installation path containing a semicolon.')
        if add_path and os.name != 'nt':
            raise ValueError('Use --no-path on this platform and add the bin directory to PATH manually.')
        source = Path(__file__).resolve().parent
        if any(not (source / name).is_file() or (source / name).is_symlink() for name in FILES):
            raise ValueError('Incomplete CLI bundle; reinstall from the project or complete skill folder.')
        contents = {name: (source / name).read_bytes() for name in FILES}
        python = str(Path(sys.executable).resolve())
        prefix.mkdir(parents=True, exist_ok=False)
        created = []
        try:
            (prefix / 'app').mkdir()
            bin_dir.mkdir()
            for name, content in contents.items():
                target = prefix / 'app' / name
                with target.open('xb') as output:
                    created.append(target)
                    output.write(content)
            entry = str((prefix / 'app' / 'cli.py').resolve())
            if os.name == 'nt':
                # Fixed quoted paths only; secret input is never accepted as a CLI argument.
                if any(c in python + entry for c in '"%!\r\n'):
                    raise ValueError('Install/Python paths cannot contain quotes, percent signs, exclamation marks or newlines.')
                wrapper = '@echo off\nsetlocal DisableDelayedExpansion\n"' + python + '" "' + entry + '" %*\nexit /b %errorlevel%\n'
                command = bin_dir / 'claude-router.cmd'
            else:
                wrapper = '#!/bin/sh\nexec ' + shlex.quote(python) + ' ' + shlex.quote(entry) + ' "$@"\n'
                command = bin_dir / 'claude-router'
            with command.open('x', encoding='utf-8', newline='') as output:
                created.append(command)
                output.write(wrapper)
            if os.name != 'nt':
                command.chmod(0o755)
        except (OSError, ValueError):
            for target in reversed(created):
                target.unlink(missing_ok=True)
            for directory in (bin_dir, prefix / 'app', prefix):
                if directory.exists():
                    directory.rmdir()
            raise
        # Packaged Windows hosts can virtualize new AppData paths. Register the
        # actual created directory so ordinary external terminals can find it.
        bin_dir = bin_dir.resolve()
        print('CLI installed at: ' + str(prefix.resolve()))
        if add_path:
            add_user_path(bin_dir)
            print('User PATH updated. Open a new terminal for the claude-router command.')
        else:
            print('Add this directory to PATH to use the command: ' + str(bin_dir))
        if not args.no_setup:
            return subprocess.call([python, entry, 'setup'])
        print('Next: claude-router setup')
        return 0
    except ValueError as exc:
        print('Error: ' + str(exc), file=sys.stderr)
        return 2
    except OSError:
        print('Error: CLI installation or PATH update failed. Check permissions; an installed copy may remain.', file=sys.stderr)
        return 2
    except (EOFError, KeyboardInterrupt):
        return 130


if __name__ == '__main__':
    raise SystemExit(main())
