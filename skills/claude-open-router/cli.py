"""Convenient commands for the Claude Code subscription/OpenRouter router."""
import argparse
import ctypes
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

import launch
import windows_credentials
from launch import hidden_key

VERSION = '0.1.0'


def config_home():
    if os.environ.get('CLAUDE_ROUTER_HOME'):
        return Path(os.environ['CLAUDE_ROUTER_HOME']).expanduser().resolve()
    if os.name == 'nt':
        return Path(os.environ.get('LOCALAPPDATA') or Path.home() / 'AppData/Local') / 'ClaudeRouter'
    return Path.home() / '.config' / 'claude-router'


def discover_claude(requested=None):
    if requested:
        candidate = Path(launch.resolve_claude(requested))
        if candidate.suffix.lower() in ('.cmd', '.bat', '.ps1'):
            raise ValueError('Choose the native Claude executable, not a shell shim.')
        return str(candidate.resolve())
    found = shutil.which('claude')
    candidates = []
    if found:
        path = Path(found)
        if path.suffix.lower() not in ('.cmd', '.bat', '.ps1'):
            candidates.append(path)
        else:
            # Known npm native package layout; never evaluate shell shim contents.
            candidates.append(path.parent / 'node_modules/@anthropic-ai/claude-code/bin/claude.exe')
    candidates.append(Path.home() / '.local/bin' / ('claude.exe' if os.name == 'nt' else 'claude'))
    for path in candidates:
        if path.is_file():
            return str(path.resolve())
    raise ValueError('Native Claude CLI not found. Run setup --claude with its executable path once.')


def load_config():
    path = config_home() / 'config.json'
    if not path.is_file():
        raise ValueError('Router is not configured. Run claude-router setup first.')
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if (not isinstance(data, dict) or set(data) != {'claude', 'models', 'key_source'}
                or not isinstance(data['claude'], str) or not data['claude']
                or not isinstance(data['models'], list) or not data['models']
                or data['key_source'] not in ('prompt', 'credential-manager')):
            raise ValueError()
        for model in data['models']:
            launch.validate_model(model)
    except (ValueError, TypeError):
        raise ValueError('Invalid router configuration; rerun claude-router setup.') from None
    return data


def launcher_args(data):
    args = ['--claude', data['claude']]
    for model in data['models']:
        args.extend(['--or-model', model])
    return args


def unique_settings_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate Claude settings keys; repair refused.')
        result[key] = value
    return result


def protect_settings_temp(path, temporary):
    """Apply the original Windows DACL before writing any settings contents."""
    lib = ctypes.WinDLL('advapi32', use_last_error=True)
    get = lib.GetNamedSecurityInfoW
    get.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32] + [ctypes.POINTER(ctypes.c_void_p)] * 5
    get.restype = ctypes.c_uint32
    set_security = lib.SetNamedSecurityInfoW
    set_security.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32] + [ctypes.c_void_p] * 4
    set_security.restype = ctypes.c_uint32
    free = ctypes.WinDLL('kernel32', use_last_error=True).LocalFree
    free.argtypes = [ctypes.c_void_p]
    free.restype = ctypes.c_void_p
    descriptor = ctypes.c_void_p()
    dacl = ctypes.c_void_p()
    if get(str(path), 1, 4, None, None, ctypes.byref(dacl), None, ctypes.byref(descriptor)):
        raise ValueError('Cannot read settings file permissions; repair refused.')
    try:
        # Protect this temporary DACL from broader parent-directory inheritance.
        if set_security(str(temporary), 1, 4 | 0x80000000, None, None, dacl, None):
            raise ValueError('Cannot protect temporary settings file; repair refused.')
    finally:
        free(descriptor)


def replace_settings(path, original, updated):
    """Replace confirmed content; refuse detected concurrent changes."""
    if path.is_symlink() or path.resolve() != path.absolute():
        raise ValueError('Redirected Claude settings paths cannot be repaired automatically.')
    fd, temporary = tempfile.mkstemp(prefix='.router-settings-', suffix='.tmp', dir=path.parent)
    attempted = False
    completed = False
    backup = temporary + '.previous'
    try:
        with os.fdopen(fd, 'wb') as output:
            if os.name == 'nt':
                protect_settings_temp(path, temporary)
            output.write(updated)
        if path.read_bytes() != original:
            raise ValueError('Claude settings changed during confirmation; rerun setup.')
        if os.name == 'nt':
            # ReplaceFile preserves the original file ACL; never ignore ACL merge errors.
            replace = ctypes.WinDLL('kernel32', use_last_error=True).ReplaceFileW
            replace.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_wchar_p,
                                ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p]
            replace.restype = ctypes.c_int
            if Path(backup).exists():
                raise ValueError('Recovery file already exists; repair refused.')
            attempted = True
            if not replace(str(path), temporary, backup, 0, None, None):
                raise ValueError('Settings replacement failed; recovery files were retained next to the settings file.')
        else:
            os.chmod(temporary, path.stat().st_mode & 0o777)
            os.replace(temporary, path)
        completed = True
        if Path(backup).exists():
            Path(backup).unlink()
    finally:
        if (not attempted or completed) and Path(temporary).exists():
            Path(temporary).unlink()


def offer_base_url_repair(project, config_dir):
    for path in launch.user_settings_paths(project, config_dir):
        if not path.is_file():
            continue
        raw = path.read_bytes()
        try:
            data = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique_settings_object)
            if not isinstance(data, dict) or not isinstance(data.get('env', {}), dict):
                raise ValueError()
        except (ValueError, UnicodeError):
            raise ValueError('Cannot safely parse Claude settings; repair refused without printing contents.') from None
        keys = [key for key in data.get('env', {}) if key.upper() == 'ANTHROPIC_BASE_URL']
        if not keys:
            continue
        print('Saved ANTHROPIC_BASE_URL conflicts with the per-launch local router: ' + str(path))
        print('Removing it affects every project using this settings file. Other settings will be preserved.')
        if not sys.stdin.isatty():
            raise ValueError('Run setup in your interactive terminal to approve this settings repair.')
        if input('Remove only ANTHROPIC_BASE_URL from this file? [y/N]: ').strip().lower() != 'y':
            raise ValueError('Settings repair declined; setup stopped before requesting a key.')
        for key in keys:
            del data['env'][key]
        newline = '\r\n' if b'\r\n' in raw else '\n'
        rendered = (json.dumps(data, ensure_ascii=False, indent=2) + '\n').replace('\n', newline)
        updated = rendered.encode('utf-8')
        if raw.startswith(b'\xef\xbb\xbf'):
            updated = b'\xef\xbb\xbf' + updated
        replace_settings(path, raw, updated)
        if json.loads(path.read_text(encoding='utf-8-sig')) != data:
            raise ValueError('Settings repair verification failed; setup stopped.')
        print('Removed only ANTHROPIC_BASE_URL; all other setting values verified unchanged.')


def setup(args):
    executable = discover_claude(args.claude)
    models = args.or_model
    if not models:
        if not sys.stdin.isatty():
            raise ValueError('Run setup in an interactive terminal or supply --or-model.')
        models = input('OpenRouter model IDs, comma-separated (without or/): ').split(',')
    models = list(dict.fromkeys(launch.validate_model(m.strip()) for m in models))
    data = {'claude': executable, 'models': models, 'key_source': 'prompt'}
    # Only setup may offer a confirmed settings repair. Startup/check stay read-only.
    launch.check_env_conflicts(os.environ)
    profile = Path(os.environ.get('CLAUDE_CONFIG_DIR') or Path.home() / '.claude').expanduser()
    offer_base_url_repair(Path.cwd(), profile)
    # Resolve remaining conflicts before any secret prompt or credential access.
    result = launch.main(launcher_args(data) + ['--check'])
    if result:
        return result
    save = args.save_key
    if save is None:
        if not sys.stdin.isatty():
            raise ValueError('Choose --save-key or --no-save-key for noninteractive setup.')
        save = os.name == 'nt' and input('Save OpenRouter key in Windows Credential Manager? [y/N]: ').lower() == 'y'
    if save and os.name != 'nt':
        raise ValueError('Secure storage is supported only on Windows. Use --no-save-key.')
    print('OpenRouter is billed separately and receives the conversation context sent to it.')
    home = config_home()
    home.mkdir(parents=True, exist_ok=True)
    # Prepare the nonsecret file before asking for the key. Atomic replacement keeps
    # the previous config usable if input is cancelled or writing the temp file fails.
    fd, temporary = tempfile.mkstemp(prefix='.config-', suffix='.json', dir=home)
    try:
        data['key_source'] = 'credential-manager' if save else 'prompt'
        with os.fdopen(fd, 'w', encoding='utf-8') as output:
            json.dump(data, output, indent=2)
            output.write('\n')
        if save:
            windows_credentials.save_key(hidden_key('OpenRouter API key (saved in Windows Credential Manager): '))
        os.replace(temporary, home / 'config.json')
    finally:
        if Path(temporary).exists():
            Path(temporary).unlink()
    print('Setup complete. From your project run: claude-router start --resume')
    if not save:
        print('Key will be requested at startup unless OPENROUTER_API_KEY is set locally.')
    print('No provider requests made. Confirm subscription authentication with /status.')
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog='claude-router', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    configure = commands.add_parser('setup', help='Find Claude, choose models, optionally store the OpenRouter key')
    configure.add_argument('--claude', help='Override native Claude executable discovery')
    configure.add_argument('--or-model', action='append', default=[])
    storage = configure.add_mutually_exclusive_group()
    storage.add_argument('--save-key', dest='save_key', action='store_true')
    storage.add_argument('--no-save-key', dest='save_key', action='store_false')
    configure.set_defaults(save_key=None)
    start = commands.add_parser('start', help='Start Claude in the current project through the router')
    start.add_argument('--resume', nargs='?', const='', metavar='SESSION')
    start.add_argument('claude_args', nargs=argparse.REMAINDER, help='Additional Claude arguments after --')
    commands.add_parser('check', help='Preflight only; no key reads or provider requests')
    commands.add_parser('forget-key', help='Delete only this router OpenRouter credential from Windows storage')
    commands.add_parser('version', help='Print this router runtime identity and version')
    args = parser.parse_args(argv)
    try:
        if args.command == 'version':
            print('claude-open-router ' + VERSION)
            return 0
        if args.command == 'setup':
            return setup(args)
        if args.command == 'forget-key':
            windows_credentials.delete_key()
            print('Saved router key removed. Environment-supplied keys are unaffected.')
            return 0
        data = load_config()
        forwarded = launcher_args(data)
        if args.command == 'check':
            return launch.main(forwarded + ['--check'])
        tail = args.claude_args[1:] if args.claude_args[:1] == ['--'] else args.claude_args
        if args.resume is not None:
            tail = ['--resume'] + ([args.resume] if args.resume else []) + tail
        provider = windows_credentials.load_key if data['key_source'] == 'credential-manager' else None
        return launch.main(forwarded + ['--'] + tail, key_provider=provider)
    except ValueError as exc:
        print('Error: ' + str(exc), file=sys.stderr)
        return 2
    except OSError:
        print('Error: unable to access router configuration; check filesystem permissions.', file=sys.stderr)
        return 2
    except (EOFError, KeyboardInterrupt):
        return 130


if __name__ == '__main__':
    raise SystemExit(main())
