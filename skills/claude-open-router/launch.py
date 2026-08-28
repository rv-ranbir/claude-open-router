"""Start the router and the user's existing Claude Code in the current project."""

import argparse
import getpass
import json
import os
from pathlib import Path
import secrets
import signal
import shutil
import subprocess
import sys
import threading
import warnings

from router import LOCAL_HEADER, RouterConfig, create_server, validate_model

CONFLICTS = {'ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN', 'ANTHROPIC_BASE_URL'}


def check_env_conflicts(env):
    conflicts = [key for key, value in env.items() if value and
                 (key.upper() in CONFLICTS or key.upper().startswith('CLAUDE_CODE_USE_'))]
    if conflicts:
        raise ValueError('Subscription mode conflicts with: ' + ', '.join(sorted(conflicts)) +
                         '. Remove these overrides in the calling shell/settings first.')


def custom_headers(value):
    lines = value.splitlines()
    forbidden = {'authorization', 'x-api-key', 'proxy-authorization', 'cookie', LOCAL_HEADER,
                 'host', 'connection', 'content-length', 'transfer-encoding'}
    for line in lines:
        if not line.strip():
            continue
        name, separator, _ = line.partition(':')
        if not separator or name.strip().lower() in forbidden:
            raise ValueError('ANTHROPIC_CUSTOM_HEADERS contains an invalid or conflicting header')
    return '\n'.join(line for line in lines if line.strip())


def build_child_env(env, base_url, token, models):
    check_env_conflicts(env)
    headers = custom_headers(env.get('ANTHROPIC_CUSTOM_HEADERS', ''))
    child = dict(env)
    # Keep the OpenRouter credential in the parent/router process, not in the
    # agent's shell environment. Do not touch native saved/OAuth credentials.
    for key in list(child):
        if key.upper() == 'OPENROUTER_API_KEY':
            child.pop(key)
    child['ANTHROPIC_BASE_URL'] = base_url
    child['ANTHROPIC_CUSTOM_HEADERS'] = (headers + '\n' if headers else '') + LOCAL_HEADER + ': ' + token
    child['CLAUDE_CODE_ENABLE_GATEWAY_MODEL_DISCOVERY'] = '1'
    if models:
        child['ANTHROPIC_CUSTOM_MODEL_OPTION'] = 'or/' + models[0]
        child['ANTHROPIC_CUSTOM_MODEL_OPTION_NAME'] = 'OpenRouter: ' + models[0]
        child['ANTHROPIC_CUSTOM_MODEL_OPTION_DESCRIPTION'] = 'Paid through OpenRouter; shares this conversation'
    return child


def load_models(path, extra):
    models = []
    if path:
        try:
            data = json.loads(Path(path).read_text(encoding='utf-8-sig'))
        except (OSError, ValueError):
            raise ValueError('Unable to read the model configuration as JSON') from None
        if not isinstance(data, dict) or set(data) != {'models'} or not isinstance(data['models'], list):
            raise ValueError('Model configuration must contain only a models array')
        models.extend(data['models'])
    models.extend(extra)
    return list(dict.fromkeys(validate_model(model) for model in models))


def user_settings_paths(project, config_dir):
    """User-editable settings only; managed policy is deliberately excluded."""
    paths = [Path(config_dir) / 'settings.json']
    project = Path(project).resolve()
    for directory in (project, *project.parents):
        paths.extend([directory / '.claude' / 'settings.json',
                      directory / '.claude' / 'settings.local.json'])
    return list(dict.fromkeys(paths))


def check_settings(project, config_dir):
    """Read settings only; never inspect .credentials.json or change any file."""
    paths = user_settings_paths(project, config_dir)
    if os.name == 'nt':
        paths.append(Path(os.environ.get('ProgramFiles', r'C:\Program Files')) /
                     'ClaudeCode' / 'managed-settings.json')
    elif sys.platform == 'darwin':
        paths.append(Path('/Library/Application Support/ClaudeCode/managed-settings.json'))
    else:
        paths.append(Path('/etc/claude-code/managed-settings.json'))
    for path in dict.fromkeys(paths):
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding='utf-8-sig'))
        except (OSError, ValueError):
            raise ValueError('Unable to inspect a Claude settings file; check its JSON and permissions') from None
        if not isinstance(data, dict):
            raise ValueError('A Claude settings file is not a JSON object')
        if data.get('apiKeyHelper'):
            raise ValueError('apiKeyHelper in Claude settings would override subscription authentication')
        env = data.get('env', {})
        if not isinstance(env, dict):
            raise ValueError('A Claude settings env field is not an object')
        check_env_conflicts(env)
        # Claude reapplies settings.env on launch and while running. Even an empty
        # override could erase the local connection/nonce or leak the OR key.
        upper_names = {name.upper() for name in env}
        for name in ('ANTHROPIC_BASE_URL', 'ANTHROPIC_CUSTOM_HEADERS', 'OPENROUTER_API_KEY'):
            if name in upper_names:
                raise ValueError(name + ' in Claude settings conflicts with process-local routing')


def resolve_claude(requested):
    candidate = shutil.which(requested)
    if candidate:
        return candidate
    path = Path(requested).expanduser()
    if path.is_file():
        return str(path.resolve())
    if requested == 'claude':
        native = Path.home() / '.local' / 'bin' / ('claude.exe' if os.name == 'nt' else 'claude')
        if native.is_file():
            return str(native)
    raise ValueError('Claude Code was not found. Install its native CLI or pass --claude with its executable path.')


def run_child(command, env):
    # A caught handler (not SIG_IGN) is reset on POSIX exec, leaving the child
    # with normal signal handling. On Windows both processes receive Ctrl+C;
    # only Claude should decide whether it cancels a turn or exits.
    previous = signal.signal(signal.SIGINT, lambda signum, frame: None)
    try:
        child = subprocess.Popen(command, env=env)
        return child.wait()
    finally:
        signal.signal(signal.SIGINT, previous)


def hidden_key(prompt='OpenRouter API key (not saved): '):
    if not sys.stdin.isatty():
        raise ValueError('Run in your interactive terminal for a hidden key prompt, or set OPENROUTER_API_KEY locally.')
    # getpass otherwise warns and falls back to echoing input on some terminals.
    with warnings.catch_warnings():
        warnings.simplefilter('error', getpass.GetPassWarning)
        try:
            return getpass.getpass(prompt)
        except getpass.GetPassWarning:
            raise ValueError('This terminal cannot hide input. Use a normal interactive terminal.') from None


def main(argv=None, *, key_provider=None):
    parser = argparse.ArgumentParser(description=__doc__, epilog=
        'Pass Claude arguments after --. Example: launch.py --or-model vendor/model -- --resume SESSION')
    parser.add_argument('--claude', default='claude', help='Native Claude executable name or path')
    parser.add_argument('--config', type=Path, help='JSON file containing a models array (no API key)')
    parser.add_argument('--or-model', action='append', default=[], metavar='PROVIDER/MODEL',
                        help='Repeat for each OpenRouter model; first is the custom picker entry')
    parser.add_argument('--check', action='store_true', help='Check local configuration without starting or making API calls')
    parser.add_argument('claude_args', nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    forwarded = args.claude_args[1:] if args.claude_args[:1] == ['--'] else args.claude_args
    try:
        if any(arg == '--bare' or arg == '--settings' or arg.startswith('--settings=') for arg in forwarded):
            raise ValueError('--bare and --settings overrides are not supported by this subscription launcher')
        models = load_models(args.config, args.or_model)
        executable = resolve_claude(args.claude)
        if os.name == 'nt' and Path(executable).suffix.lower() in ('.cmd', '.bat'):
            raise ValueError('Use the native claude.exe on Windows, not an npm .cmd/.bat shim')
        config_dir = Path(os.environ.get('CLAUDE_CONFIG_DIR') or Path.home() / '.claude').expanduser()
        check_settings(Path.cwd(), config_dir)
        token = secrets.token_urlsafe(32)
        # Validate all environment conflicts before prompting for a secret.
        build_child_env(os.environ, 'http://127.0.0.1:1', token, models)
        if args.check:
            print('Local checks passed. Claude executable found; settings/profile unchanged.')
            print('No API calls made. Verify subscription authentication with /status during the live check.')
            return 0
        key = os.environ.get('OPENROUTER_API_KEY')
        if not key and key_provider is not None:
            key = key_provider()
        if not key:
            key = hidden_key()
        config = RouterConfig(openrouter_key=key, local_token=token, models=tuple(models))
        server = create_server(config)
        base = f'http://127.0.0.1:{server.server_port}'
        child_env = build_child_env(os.environ, base, token, models)
        thread = threading.Thread(target=server.serve_forever,
                                  kwargs={'poll_interval': 0.05}, daemon=True)
        thread.start()
        print('Local model router started. Native names -> Anthropic; or/provider/model -> OpenRouter.', flush=True)
        print('OpenRouter receives the context sent with each prefixed request. No automatic paid fallback.', flush=True)
        print('Profile and working directory unchanged. Verify subscription login with /status.', flush=True)
        try:
            # No shell interpolation, no secret in argv, no cwd/profile substitution.
            return run_child([executable, *forwarded], child_env)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(2)
    except (ValueError, OSError) as exc:
        # ValueErrors above are authored messages, never raw config/key values.
        message = str(exc) if isinstance(exc, ValueError) else 'Unable to start the local router or Claude executable'
        print('Error: ' + message, file=sys.stderr)
        return 2
    except (EOFError, KeyboardInterrupt):
        return 130


if __name__ == '__main__':
    raise SystemExit(main())
