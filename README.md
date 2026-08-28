# Claude OpenRouter Router

Use one Claude Code session, profile, and conversation while manually switching between native Claude subscription models and separately billed OpenRouter models.

[![skills.sh](https://skills.sh/b/rv-ranbir/claude-open-router)](https://skills.sh/rv-ranbir/claude-open-router)
[![Release](https://img.shields.io/github/v/release/rv-ranbir/claude-open-router)](https://github.com/rv-ranbir/claude-open-router/releases)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> [!IMPORTANT]
> This supports the **Claude Code terminal CLI only**. Installing its skill in Codex gives Codex instructions for operating Claude Code; it does not route Codex requests.

> [!WARNING]
> Offline behavior and the published package are verified. A live native Claude → OpenRouter → native session has not yet been certified. See [Verification status](#verification-status).

## Routing

| Claude Code model | Upstream | Credential |
|---|---|---|
| Name without `or/` | Anthropic | Claude Code's existing subscription authentication |
| `or/provider/model` | OpenRouter, after removing `or/` | Your separately billed OpenRouter key |

Routing is manual. There is no automatic fallback, paid retry, or quota-based provider switch.

## Prerequisites

- Windows 10 or 11 for the verified install path and Credential Manager support.
- Node.js/npm with `npx` available for skill installation.
- Python 3.10 or newer; no pip packages are required.
- The unmodified Claude Code terminal CLI, already logged in to your subscription.
- An OpenRouter API key and exact model ID for a model that supports the tools you need.

macOS, Linux, and WSL can use the standard-library router, but their installation and live provider flow are not yet certified.

## Quick start

### 1. Confirm native subscription login

```powershell
claude
```

Run `/status` in Claude. Confirm it reports subscription login rather than an Anthropic API key or Console billing. Exit with `/exit`; do not run `/logout`.

### 2. Install the skill

```powershell
npx skills add rv-ranbir/claude-open-router -g -a claude-code --copy -y
```

Start Claude Code after installation:

```powershell
claude
```

Then invoke:

```text
/claude-open-router install
```

The skill verifies any existing `claude-router` command and asks before installing the CLI or changing your Windows user PATH. It uses `--no-setup`, so no secret is requested inside the agent session.

### 3. Configure models and your key

Open a new PowerShell terminal and change to the project where Claude will work:

```powershell
Set-Location "D:\path\to\your-project"
claude-router setup
```

Setup finds native Claude, asks for OpenRouter model IDs **without** `or/`, runs preflight, and offers Windows Credential Manager storage. Enter the OpenRouter key only in this hidden local prompt. Never paste it into Claude, chat, command arguments, settings JSON, model configuration, or the repository.

### 4. Check and launch

```powershell
claude-router version
claude-router check
claude-router start --resume
```

`start --resume` opens Claude's conversation picker. Use `claude-router start` for a new conversation.

### 5. Switch in the same conversation

After the current assistant turn finishes:

```text
/model or/provider/model
/model sonnet
```

The first command selects OpenRouter. The second returns to native Anthropic routing.

## How it works

```mermaid
flowchart LR
    C[Claude Code CLI] -->|temporary loopback URL| R[Local router]
    R -->|native model<br/>original body + native auth| A[Anthropic]
    R -->|or/ model<br/>OpenRouter key only| O[OpenRouter]
    O --> P[Selected provider]
```

`launch.py` starts the loopback router and the existing, unmodified Claude Code CLI in the current directory. Only the Claude child receives the temporary `ANTHROPIC_BASE_URL`. The launcher preserves `CLAUDE_CONFIG_DIR` and never replaces Claude subscription authentication with the OpenRouter key.

- Native names pass through with original body bytes and required OAuth capabilities.
- `or/provider/model` goes to OpenRouter as `provider/model`.
- OpenRouter gets a new header allowlist containing only its credential and required protocol headers.
- Native tokens, cookies, arbitrary custom headers, and account metadata never go to OpenRouter.
- Background and subagent calls follow their own model IDs and may still consume native quota.

## Command reference

| Command | Purpose |
|---|---|
| `claude-router version` | Print runtime identity/version without reading configuration |
| `claude-router setup` | Discover Claude, choose models, preflight, and choose key storage |
| `claude-router check` | Preflight without key reads or provider requests |
| `claude-router start` | Start a new routed Claude conversation |
| `claude-router start --resume` | Open Claude's resume picker |
| `claude-router start --resume SESSION` | Resume a specific session |
| `claude-router forget-key` | Delete only this router's saved Credential Manager key |

### Setup examples

```powershell
# Configure multiple models
claude-router setup --or-model "openai/gpt-5.2" --or-model "google/gemini-2.5-pro"

# Specify native Claude if discovery fails
claude-router setup --claude "C:\path\to\claude.exe"

# Choose key storage
claude-router setup --save-key
claude-router setup --no-save-key
```

`--save-key` stores or replaces the key in Windows Credential Manager. `--no-save-key` uses the startup environment or private startup prompt; it does not delete an older key.

### Launch examples

```powershell
claude-router start -- --model sonnet
claude-router start --resume "session-id" -- --model sonnet
```

Pass extra Claude arguments after `--`.

Direct use from a trusted checkout or installed bundle:

```powershell
python launch.py --or-model "provider/model" --check
python launch.py --or-model "provider/model" -- --resume
```

Direct `launch.py` does not load the CLI's saved configuration or stored key automatically.

## Installation options

### Claude Code: latest

```powershell
npx skills add rv-ranbir/claude-open-router -g -a claude-code --copy -y
```

Equivalent explicit path:

```powershell
npx skills add https://github.com/rv-ranbir/claude-open-router/tree/main/skills/claude-open-router -g -a claude-code --copy -y
```

### Reproducible v0.1.0

```powershell
npx skills@1.5.23 add https://github.com/rv-ranbir/claude-open-router/tree/v0.1.0/skills/claude-open-router -g -a claude-code --copy -y
```

### Codex guidance

```powershell
npx skills add rv-ranbir/claude-open-router -g -a codex --copy -y
```

Invoke `$claude-open-router` in Codex. This installs guidance only; it does not change Codex models, providers, authentication, or its conversation.

### Offline skill installation

Run these from a cloned/extracted repository or a complete portable bundle containing `install_skill.py`:

```powershell
Set-Location "D:\path\to\claude-open-router"
python install_skill.py --target claude
python install_skill.py --target codex
python install_skill.py --skills-dir "D:\Projects\skill-bundles"
```

The offline installer copies the self-contained payload, excludes credentials and local model configuration, and refuses overwrite.

### Direct CLI installation

Run these from a cloned/extracted repository or complete installed skill bundle containing `install_cli.py`:

```powershell
Set-Location "D:\path\to\claude-open-router"

# Interactive install and setup
python install_cli.py

# Install only; add Windows user PATH
python install_cli.py --add-path --no-setup

# Custom location; no PATH change
python install_cli.py --prefix "D:\Tools\ClaudeRouter" --no-path --no-setup
```

Automatic PATH registration and saved-key storage are Windows-only. On macOS, Linux, or WSL use `--no-path` and `setup --no-save-key`. Those platforms are not live-certified.

## OpenRouter key and configuration

Key lookup at `start`, after preflight:

1. `OPENROUTER_API_KEY` in the calling terminal environment.
2. This router's Windows Credential Manager entry when saved-key mode is configured.
3. A hidden interactive startup prompt.

The key is removed from Claude's child environment. Credential Manager errors stop startup; there is no plaintext fallback. A terminal that cannot hide input is rejected rather than echoing the key.

| Data | Default location |
|---|---|
| Windows CLI runtime | `%LOCALAPPDATA%\ClaudeRouter\cli` |
| Windows nonsecret config | `%LOCALAPPDATA%\ClaudeRouter\config.json` |
| Other-system config | `~/.config/claude-router/config.json` |
| Windows saved key | Credential target `ClaudeOpenRouter/OpenRouter` |

`CLAUDE_ROUTER_HOME` overrides the router data directory. Nonsecret configuration contains only the native Claude path, model IDs, and key source; it is independent of `CLAUDE_CONFIG_DIR`.

Other same-user programs can access generic Windows credentials. Saved storage is not isolation from malicious local software.

## Saved base URL repair

Run setup from the intended project. For each conflicting settings file it shows the path and asks:

```text
Remove only ANTHROPIC_BASE_URL from this file? [y/N]:
```

After confirmation it removes only that entry and verifies other parsed values remain unchanged. It refuses malformed or duplicate JSON, redirected paths, managed settings, concurrent edits, and noninteractive approval. Authentication values, `apiKeyHelper`, managed policy, and shell variables are never repaired automatically. `start` and `check` are always read-only.

## Context and compatibility

Claude Code owns the conversation and sends its active request context after each switch. Selecting OpenRouter can send relevant code, earlier messages, and tool results to OpenRouter and its serving provider, not only the newest prompt.

For non-Claude models, the router removes unsupported opaque thinking blocks, Claude-specific controls, effort hints, and tool cache/deferred-loading fields. It preserves ordinary text, tool calls, and tool results. Unsupported server tools, tool references, Anthropic-hosted files, and messages left empty after adaptation fail explicitly.

Models are not interchangeable:

- Context and output limits differ.
- Thinking formats may be incompatible when switching back.
- Claude tools may not exist on another model.
- Claude Code may filter some discovered non-Claude IDs.
- Only the first configured OpenRouter model gets a custom picker entry.

Try the full `/model or/provider/model` command. If Claude rejects it before a router request, configure that model first or check the Claude CLI version. Test a harmless read-only tool call before relying on a model.

## Security properties

- Loopback-only `127.0.0.1` listener with automatic port and random access token.
- Host, browser Origin, and Referer checks; no CORS.
- No Claude credential-file reads.
- Native bodies and required OAuth headers pass through.
- Only OpenRouter's credential and allowlisted headers reach OpenRouter.
- No prompt, header, key, request, or upstream-error logging.
- No redirects, disabled TLS verification, automatic retry, or paid fallback.
- `CLAUDE_CONFIG_DIR` and unrelated environment values are preserved.
- `--settings` and `--bare` are rejected.

The router sees native credentials transiently while forwarding native requests, and Claude tools inherit the local access token. It is not a boundary against malicious code running as your OS user. Use trusted projects and never expose it as a shared service.

## Update and uninstall

### Update the skill

```powershell
npx skills update claude-open-router -g -y
```

This does not replace the separately installed CLI runtime.

### Update the CLI runtime

Exit all routed Claude sessions. Resolve and inspect the current installation before moving it:

```powershell
$routerCommand = Get-Command claude-router -ErrorAction Stop
$routerBin = Split-Path -Parent $routerCommand.Source
$routerCli = Split-Path -Parent $routerBin
$routerCli
```

After confirming that `$routerCli` is this router's installation directory:

```powershell
Move-Item -LiteralPath $routerCli -Destination "$routerCli.backup"
```

Invoke `/claude-open-router install` from the updated skill, open a new terminal, then run `claude-router version`, `claude-router check`, and the live checklist. Retain the backup until the new runtime passes. Nonsecret configuration and the saved key live separately and survive runtime replacement.

### Uninstall

First resolve the exact runtime and PATH entry, then remove the saved key and skill:

```powershell
$routerCommand = Get-Command claude-router -ErrorAction Stop
$routerBin = Split-Path -Parent $routerCommand.Source
$routerCli = Split-Path -Parent $routerBin
$routerCli
$routerBin

claude-router forget-key
npx skills remove claude-open-router -g -a claude-code -y
```

After reviewing both displayed paths, use this guarded cleanup to remove only that runtime and its exact Windows user PATH entry:

```powershell
if ((Read-Host "Type REMOVE to delete $routerCli") -ne "REMOVE") {
    throw "Cancelled"
}

$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
$keptEntries = $userPath -split ";" |
    Where-Object { $_.Trim().Trim('"') -ne $routerBin }
[Environment]::SetEnvironmentVariable(
    "Path",
    ($keptEntries -join ";"),
    "User"
)
Remove-Item -LiteralPath $routerCli -Recurse
```

Open a new terminal afterward. The nonsecret configuration remains by default so reinstalling can reuse it. To remove the default Windows configuration too, inspect it first and then delete it explicitly:

```powershell
Get-Content -LiteralPath "$env:LOCALAPPDATA\ClaudeRouter\config.json"
Remove-Item -LiteralPath "$env:LOCALAPPDATA\ClaudeRouter\config.json"
```

Do not use that default path when `CLAUDE_ROUTER_HOME` was set. The configuration never contains the OpenRouter key.

### Bypass the router

Exit Claude with `/exit` and run ordinary `claude`. If Claude remembered a prefixed model:

```powershell
claude --model sonnet
```

The temporary loopback URL needs no cleanup.

## Troubleshooting

| Symptom | Safe command or action |
|---|---|
| `claude-router` not found | Open a new terminal and run `claude-router version` |
| Unexpected router command | Run `Get-Command claude-router` and `claude-router version`; v0.1.0 prints `claude-open-router 0.1.0` |
| Claude resolves to an npm shim | Use `claude-router setup --claude "C:\path\to\claude.exe"` with the verified native executable |
| Saved `ANTHROPIC_BASE_URL` conflict | Review setup's per-file prompt; removal may affect other projects |
| Authentication, policy, or shell conflict | Resolve that exact conflict separately; never bypass preflight |
| Key prompt cannot hide input | Run setup in a real terminal; never paste the key into chat |
| Model absent or rejected | Verify its ID, configure it first, and try `/model or/provider/model` |
| Native quota exhausted | Wait or switch manually with separate billing; no automatic fallback |
| OpenRouter auth fails | Verify the local OpenRouter key; never substitute Claude's credential |
| Tool/context fails after switching | Return to a compatible model or shorten the conversation |

## Known limitations

- No automatic paid fallback or provider retry.
- Background/subagent model IDs can still use native quota.
- OpenRouter token counting returns 404 so Claude Code can use its fallback.
- Some Anthropic server tools, MCP content, files, thinking formats, and newer features are not portable.
- Immediate cancellation of billing during a silent upstream response is not guaranteed.
- Corporate proxies, remote control, IDE integration, and multi-user hosting are not implemented.
- macOS, Linux, WSL, and live provider combinations are not certified.

## Verification status

Offline evidence:

- 66 tests: 65 passed and one opt-in Credential Manager integration test skipped.
- Real loopback coverage for routing, streaming, credential isolation, conversation forwarding, quotas, and validation.
- CLI lifecycle, settings repair, package isolation, compilation, and metadata checks passed.
- Published `v0.1.0` retrieved through `skills@1.5.23` with all ten files; CLI reported `claude-open-router 0.1.0`.
- No real OpenRouter key or inference request was used.

Live certification still requires native response, OpenRouter switch, recall plus harmless tool call, return to native, provider attribution, and lifecycle/resume checks. See [VERIFICATION.md](VERIFICATION.md).

## Development

Python 3.10 or newer; standard library only.

```powershell
python -m unittest discover -s tests -v
python -m py_compile launch.py router.py cli.py windows_credentials.py install_cli.py install_skill.py
python launch.py --help
```

The offline suite uses temporary loopback servers and fake credentials; it does not call providers.

## Documentation

- [Anthropic subscriptions and gateways](https://code.claude.com/docs/en/llm-gateway#subscriptions-and-gateways)
- [Anthropic gateway protocol](https://code.claude.com/docs/en/llm-gateway-protocol)
- [Anthropic custom model options](https://code.claude.com/docs/en/model-config#add-a-custom-model-option)
- [Claude Code skills](https://code.claude.com/docs/en/slash-commands)
- [OpenRouter Claude Code integration](https://openrouter.ai/docs/cookbook/coding-agents/claude-code-integration)
- [OpenRouter Anthropic Messages API](https://openrouter.ai/docs/api/api-reference/anthropic-messages/create-messages)
- [skills CLI](https://github.com/vercel-labs/skills)

The direct OpenRouter guide replaces client authentication and may tell users to log out. That is a different setup. This router keeps subscription authentication and substitutes credentials only for OpenRouter requests.

## License

[MIT](LICENSE)
