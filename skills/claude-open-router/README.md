# Local model router for Claude Code

**This router targets the Claude Code terminal CLI only. It does not route Codex
CLI or Codex desktop requests.** Installing its skill in Codex gives Codex setup
and troubleshooting instructions for Claude Code; it does not change Codex
models, providers, authentication, or the current Codex conversation.

One running Claude Code client, its existing profile, and its existing conversation.
Choose the upstream by model name:

| Model sent by Claude Code | Upstream | Credential |
|---|---|---|
| Any name without `or/` | Anthropic | The credential Claude Code already sends |
| `or/provider/model` | OpenRouter, with `or/` removed | Your OpenRouter API key |

**Release status: experimental; not yet production-ready.** The skill installer
and router have passed the offline suite, but native subscription to OpenRouter
to native switching has not been verified in a live Claude Code session.
See [VERIFICATION.md](VERIFICATION.md) for evidence and outstanding checks.
This is a personal local utility, not an Anthropic-supported multi-model product.

## Client compatibility

| Use | Scope of this package |
|---|---|
| Route Claude Code terminal requests | Implemented; live subscription/OpenRouter switching remains unverified |
| Install the skill in Claude Code | Adds guidance for configuring and operating this router |
| Install the skill in Codex | Adds guidance for helping set up Claude Code; does not route Codex itself |
| Switch a Codex conversation to OpenRouter through this router | Not implemented |
| Use a Claude subscription to authenticate Codex requests | Not implemented |
| Attach the router to an already running client | Not implemented; exit and resume Claude Code through the launcher |

A skill is agent instructions plus bundled tools, not a provider integration into
its host. The client launched by this package is always Claude Code, regardless
of the skill's installation destination.

## Install without cloning

Install the self-contained skill globally for Claude Code with the open-source
[`skills` CLI](https://github.com/vercel-labs/skills):

```powershell
npx skills@1.5.23 add https://github.com/rv-ranbir/claude-open-router/tree/v0.1.0/skills/claude-open-router -g -a claude-code --copy -y
```

This requires Node.js/npm and network access for installation. It copies only the
packaged `skills/claude-open-router` directory into Claude's skill location; it
does not clone a working repository, install Python packages, change Claude
settings, read credentials, or make provider requests.

Start Claude Code after installation and invoke:

```text
/claude-open-router install
```

Claude checks for the command and, with your approval, runs the skill's bundled
CLI installer with `--add-path --no-setup`. You do not need to find or type the
installed skill path. Open a new PowerShell terminal afterward, change to the project Claude should
work on, and run setup yourself so project/parent settings are checked and the
OpenRouter key stays in a hidden local prompt:

```powershell
Set-Location "D:\path\to\your-project"
claude-router setup
```

Setup discovers the native Claude executable, asks for exact OpenRouter model IDs,
runs preflight, and offers to save the key in Windows Credential Manager. Never
paste the key into Claude, chat, command arguments, settings JSON, or this repository.

Then use these commands from the project Claude should work on:

```powershell
claude-router check
claude-router start
claude-router start --resume
```

`start --resume` opens Claude's conversation picker; `start --resume SESSION`
resumes a specific session. Extra Claude arguments go after `--`, for example
`claude-router start -- --model sonnet`.

If you are developing from a checkout, `python install_cli.py` remains available.
It can register the Windows user PATH and start setup interactively. For
installation without configuration, use `python install_cli.py --add-path
--no-setup`. A custom destination can use `--prefix` with `--no-path`; add its
`bin` directory to PATH yourself. Automatic PATH registration and saved-key
storage are Windows-only. On other systems use `--no-path` and setup with
`--no-save-key`; that path has not been tested live here.

The command uses the Python executable that installed it; reinstall if Python
moves. Packaged Windows hosts may redirect AppData storage, so retain the actual
installation path printed by the installer.

### Setup repairs saved base-URL conflicts

A saved `ANTHROPIC_BASE_URL` tells Claude to use an existing endpoint, which can
interfere with this router's temporary localhost URL. Run `claude-router setup`
from your intended project; you do not need to edit JSON manually.

For each conflicting user/project settings file, setup shows the path, warns that
other projects using it will be affected, and asks:

```text
Remove only ANTHROPIC_BASE_URL from this file? [y/N]:
```

Answer `y` only if you want to remove that override. Setup preserves all other
setting values and verifies the result; JSON indentation may be normalized. It
refuses malformed/duplicate-key JSON, redirected paths, and detected concurrent
edits. On Windows, temporary files receive the original access permissions before
any settings contents are written, and replacement preserves the settings file's
ACL; if replacement
fails, adjacent recovery files may remain for manual recovery. No setting values
or endpoint URLs are printed.

Only the base-URL entry is eligible. Authentication keys/tokens, `apiKeyHelper`,
managed policy, and calling-shell environment variables are never changed by this
repair. Those conflicts still require separate resolution. Declining or running
without an interactive terminal stops setup before key entry. Each file requires
its own confirmation; already-approved repairs remain if a later step is cancelled.
`start` and `check` never repair settings or prompt to change them.

### Configuration and key storage

On Windows the default runtime is `%LOCALAPPDATA%\ClaudeRouter\cli`, and nonsecret
settings are in `%LOCALAPPDATA%\ClaudeRouter\config.json`. Other systems use
`~/.config/claude-router`. `CLAUDE_ROUTER_HOME` overrides that data directory.
Configuration contains only Claude's executable path, model IDs, and the selected
key source. It never contains an API key and is independent of `CLAUDE_CONFIG_DIR`.

Key lookup on `start`, **after preflight**, is:

1. `OPENROUTER_API_KEY` from the calling environment, if present.
2. This router's Windows Credential Manager entry, if saved-key mode is configured.
3. A hidden interactive prompt if no key was found.

`check` does not read saved keys or make inference requests. Credential Manager
errors stop startup; there is no plaintext-storage fallback. A terminal that cannot
hide key input is rejected rather than echoing the key. The key never goes into
command arguments or the Claude child environment.

Use `claude-router setup --save-key` to save/replace the key, or
`claude-router setup --no-save-key` to use startup prompts/environment instead.
The latter does not delete an earlier stored key. To delete it explicitly:

```powershell
claude-router forget-key
```

The entry `ClaudeOpenRouter/OpenRouter` is shared by this router's configurations
for the same Windows user. No Claude credentials are read from Credential Manager.
Other applications running as that Windows user can access generic credentials;
secure storage is not isolation from malicious local tools. The implementation uses
[Microsoft's Credential Manager API](https://learn.microsoft.com/en-us/windows/win32/api/wincred/ns-wincred-credentialw).

### Update or uninstall the CLI

Stop running router sessions first. Move the existing `cli` installation aside,
then rerun the installer; existing installation directories are never overwritten.
Retain the old copy until the new version passes preflight and your live checks.
To roll back, restore the old copy to the original location. Nonsecret configuration
and the saved key are separate and survive runtime updates.

Before uninstalling, use `claude-router forget-key` if you want the saved key deleted.
Remove only the installed `cli` directory and its `bin` entry from your user PATH;
optionally remove the separate router configuration. Do not remove Claude settings.

## Install for Codex or from a checkout

The router cannot route Codex CLI or Codex desktop requests. Installing the skill
for Codex only gives Codex the same instructions for operating Claude Code:

```powershell
npx skills@1.5.23 add https://github.com/rv-ranbir/claude-open-router/tree/v0.1.0/skills/claude-open-router -g -a codex --copy -y
```

In Codex, invoke `$claude-open-router`. In Claude Code, invoke
`/claude-open-router`. If the personal skill directory did not exist when the
agent started, restart the agent after installation.

For an offline installation from a trusted checkout, the standard-library fallback
is still supported:

```powershell
python install_skill.py --target claude
python install_skill.py --target codex
python install_skill.py --skills-dir "D:\Projects\skill-bundles"
```

`--target` selects only the skill host, never the client being routed. The fallback
copies the same reviewed payload as `npx skills add`, refuses to overwrite an
existing destination, and never packages keys or local model configuration.

The recommended npx command pins both `skills@1.5.23` and this package's
`v0.1.0` release tag. For a later release, review its notes, replace the tag in
the command, and install that release; do not silently float production installs
to a moving branch. Skill updates and CLI runtime updates are separate. Before
updating the runtime, stop routed sessions, move the existing CLI directory aside,
invoke the new skill's install flow, and retain the old runtime until preflight and
live checks pass. Use `claude-router forget-key` before uninstalling only if you
also want this router's saved Credential Manager entry deleted.

## Production-readiness gates

Passing offline tests proves the covered local behavior, not provider compatibility
or billing. Before relying on this for regular work:

1. Complete the live checklist in [VERIFICATION.md](VERIFICATION.md) using a
   disposable project and non-sensitive conversation. Record the date, OS, Python
   and Claude CLI versions, exact model IDs, and pass/fail outcomes without keys,
   account identifiers, prompts, or raw request traces.
2. Verify native subscription authentication and native request success; then
   OpenRouter selection, conversation recall, a harmless tool call, and return to
   native in the same session. Confirm provider attribution using subscription
   status and OpenRouter Activity. Absence from Activity alone is not proof of
   native success.
3. Verify real terminal Ctrl+C, exit/router shutdown, and conversation resume.
   Test each intended model's context and tool compatibility; the first custom
   picker entry does not establish that every advertised model is selectable.
4. Retain a known-good package outside the active skill-discovery directory.
   Recheck after Claude CLI, provider/model, or router updates. A live pass applies
   only to the recorded combination, not every model or platform.

No live combination is currently certified by this project. Installation tests
were run on Windows with Python 3.14.6; macOS/Linux execution and real agent skill
discovery have not been verified here. There is no availability guarantee, managed
service, unattended failover, or shared-host security boundary. Keep direct Claude
startup available as the rollback path.

## Requirements

- Python 3.10 or newer. No pip packages are required.
- The unmodified Claude Code terminal CLI, already logged in to your subscription.
  On Windows use the native `claude.exe`, not an npm `.cmd` shim. If using WSL, run
  Python, this launcher, and Claude Code inside the same WSL distribution.
- An OpenRouter API key and a model that supports tools. Never paste the key into
  chat or commit it to a project. Requests to OpenRouter have separate billing.
- A recent Claude Code version with custom model options. Model discovery and
  arbitrary gateway model selection vary by version and must be checked live.

## Start from your project directory

First run ordinary Claude and check `/status`: it must report subscription login,
not an API key or Console billing. Exit with `/exit`; do not run `/logout`.

From your intended project, after CLI installation and setup:

```powershell
claude-router check
claude-router start --resume
```

Select the existing Claude conversation in the resume picker. For a new conversation,
use `claude-router start`. No second profile or conversation-copy mechanism is used.
The router cannot attach to an already running Claude process. Exit that process
normally and resume through the launcher; subsequent model switches are intended
to happen within the same running session.

Preflight checks common settings conflicts but does not prove account billing.
Existing parent-directory settings still apply. In the inspected local environment,
`D:\Projects\.claude\settings.local.json` contained an `ANTHROPIC_BASE_URL` override;
that one entry was removed with explicit user approval on 2026-08-28. All other
setting values were verified unchanged, and key-free preflight now passes. Future
conflicts can be handled through setup's per-file confirmation.

If auto-discovery fails, specify the native executable once with
`claude-router setup --claude "C:\path\to\claude.exe"`. Python and Claude must run
in the same environment if using WSL. The original `launch.py` remains available
for direct invocation; run `python launch.py --help` from the checkout for its flags.
It does not automatically load the CLI's saved configuration or stored key.

## Switch during the conversation

After the assistant finishes its current turn:

```text
/model or/provider/model
/model sonnet
```

For another provider, use `/model or/` followed by its exact OpenRouter model ID.
The prefix is case-sensitive. The router does not resolve Anthropic aliases;
Claude Code normally resolves `sonnet`/`opus` before sending the request.

Rerun `claude-router setup` to change models; enter comma-separated IDs or repeat
`--or-model` on the setup command. For direct `launch.py` invocation, copy
`models.example.json`, fill its `models` array with real IDs without the `or/`
prefix, and pass `--config` with that file's path. Keys do not belong in this file.

The first configured model gets a custom picker entry labelled `OpenRouter: ...`.
The router also advertises all configured models at `/v1/models`. Claude Code's
gateway discovery filters some non-Claude IDs; do not assume every ID will appear
in the menu. Try the full `/model or/provider/model` command. If your CLI rejects
it before reaching the router, update/check the CLI or make that ID the first
custom entry at launch. Multi-model picker acceptance is part of the live checks.
The configured list is a convenience list, not an access-control allowlist.

## What happens to context

Claude Code remains the owner of the conversation and sends its active context on
each request. Native requests keep their body bytes unchanged. Switching does not
copy a chat into another profile or replace the transcript with a handoff note.

**Choosing an OpenRouter model sends the context included in that request to
OpenRouter and the provider serving that model**, including relevant code, earlier
messages and tool results. It is not limited to your most recent prompt. Do not
switch a confidential conversation unless those providers may receive it.

For non-Anthropic models only, the router removes opaque thinking blocks,
Claude-specific thinking/context controls, effort hints, and tool cache/deferred
loading fields. It preserves ordinary text, tool calls and tool results; it does
not invent replacement messages. Unsupported server tools, tool references,
Anthropic-hosted file references, or messages left empty after adaptation fail
explicitly. Native requests are never adapted. OpenRouter handles the actual
Anthropic-message-to-provider conversion.

This is not a guarantee of identical reasoning, model capabilities or context
capacity. A smaller model may reject a long conversation. Switch between completed
turns and test a small tool action before relying on a new model. Returning from a
different model to Claude may also encounter thinking-signature compatibility.

## Subscription and security boundaries

- Claude Code receives a temporary `ANTHROPIC_BASE_URL` pointing at loopback. The
  launcher does **not** set `ANTHROPIC_AUTH_TOKEN` or `ANTHROPIC_API_KEY`, nor read
  `.credentials.json`. Claude Code retains ownership of its login and refresh.
- Native credentials pass only to the fixed Anthropic endpoint. OpenRouter gets
  a fresh header allowlist containing only its own authorization, API version,
  content type and applicable non-OAuth beta capabilities. Account metadata is
  removed from OpenRouter request bodies.
- Normal routing, `start`, and `check` never edit Claude settings or global
  environment. Interactive `setup` can remove only a saved `ANTHROPIC_BASE_URL`
  after confirmation for that file. The separate CLI installer can add its command
  directory to the Windows user PATH with consent. The existing
  `CLAUDE_CONFIG_DIR`, if any, is preserved. Claude itself may still save its normal
  session history, selected model and model-discovery cache.
- The server binds only to `127.0.0.1` on an automatically chosen port. Every
  request needs a random per-launch token. Browser Origin/Referer requests and
  unexpected Host headers are rejected. No CORS is enabled.
- The router does not log prompts, headers, keys or upstream errors, does not
  follow redirects, does not disable TLS verification, and does not retry a
  request or switch providers automatically.
- The router sees credentials transiently in memory to forward native requests.
  It is not a security boundary against malicious code running as your OS user.
  Claude's tools also inherit the local router access token. Use trusted projects;
  do not expose the listener, run it as a shared service, or enable request dumps.
- `--settings` and `--bare` arguments are rejected because they can undermine the
  checked routing/authentication assumptions. Existing managed policies still
  apply. Preflight covers common settings files, not every remotely managed or
  registry-delivered policy. Always verify `/status`.

Anthropic documents that using only `ANTHROPIC_BASE_URL` can preserve a saved
subscription credential, provided the gateway forwards the OAuth beta capability.
This utility follows that path; it does not extract tokens, impersonate a client,
or turn a subscription into a third-party credential service.

## Limits of this version

- No automatic paid fallback. A native 429 remains a native 429.
- Each request follows **its own** model field. Background and subagent calls that
  still use native model IDs remain native, even when your main model is on
  OpenRouter. They can still hit subscription limits. This version does not
  rewrite all background calls to the selected main model.
- OpenRouter token counting returns 404 so Claude Code can use its own fallback.
  Context limits and output-token limits are not estimated or silently changed.
- Anthropic server-side tools, some MCP tool-search content and newer features are
  not universally portable. If needed, start with `ENABLE_TOOL_SEARCH=false` in
  your calling shell; that also affects native requests in the session.
- API stream errors are forwarded. If an upstream connection fails after response
  headers, the stream closes; Claude decides whether to retry. A cancelled client
  is noticed when the next upstream chunk is written, so this utility does not
  guarantee immediate cancellation of upstream billing during a silent response.
- Only direct HTTPS egress is implemented. Corporate HTTPS proxy support, remote
  control, GUI/IDE launch integration and multi-user hosting are out of scope.

## Troubleshooting without changing authentication

| Symptom | Safe next step |
|---|---|
| PATH resolves to a Windows npm shim | Locate the native executable used by that shim and pass `--claude` explicitly |
| Preflight reports a saved `ANTHROPIC_BASE_URL` | Run `claude-router setup` in that project and review its per-file removal prompt; other projects using the file can be affected |
| Preflight reports an authentication, managed-policy, or shell-environment override | Setup does not edit these; resolve the specific conflict with authorization. Do not bypass preflight or replace the profile |
| No hidden key prompt in an agent tool terminal | Run the launcher yourself in an interactive terminal. Do not paste the key into chat or tool arguments |
| Model rejected or absent from the picker | Check the exact model ID and try it as the first configured entry; do not silently choose another paid model |
| Unsupported content, auth failure, or native quota error | Stop and report the error category without raw traces. No automatic provider fallback, credential substitution, or paid retry |

The install target never fixes these issues and never grants permission to edit
persistent settings or make paid requests. Native authentication remains owned
by Claude Code. Do not log out or apply direct-OpenRouter authentication overrides.

## Stop or revert

Use `/exit` in Claude Code. The launcher shuts down the router and returns Claude's
exit code. Ctrl+C remains under Claude's interactive cancellation handling.
Run ordinary `claude` to return to a direct connection. If Claude remembered a
prefixed model, run `claude --model sonnet` to select a native model explicitly.
The temporary routing URL needs no cleanup. Any saved endpoint removed with your
setup confirmation stays removed; restoring an earlier custom endpoint is a
separate settings change, not part of ordinary router shutdown.

## Verify locally

From the repository checkout (the installed skill does not include `tests/`):

```text
python -m unittest discover -s tests -v
python -m py_compile launch.py router.py cli.py windows_credentials.py install_cli.py install_skill.py
python launch.py --help
```

These tests contact only temporary loopback servers and use fake credentials.
For an installed skill, use `python "<skill-folder>/launch.py" --help` and run
`--check` from your intended project; preflight makes no API requests and may
report existing configuration conflicts.

## Reference documentation

- [Anthropic: subscriptions and gateways](https://code.claude.com/docs/en/llm-gateway#subscriptions-and-gateways)
- [Anthropic: gateway protocol and model discovery](https://code.claude.com/docs/en/llm-gateway-protocol)
- [Anthropic: custom model options](https://code.claude.com/docs/en/model-config#add-a-custom-model-option)
- [OpenRouter: Claude Code integration](https://openrouter.ai/docs/cookbook/coding-agents/claude-code-integration)
- [OpenRouter: Anthropic Messages endpoint](https://openrouter.ai/docs/api/api-reference/anthropic-messages/create-messages)

The direct OpenRouter guide recommends replacing client authentication and logging
out of a cached account. That is a different configuration from this router:
here Claude retains native authentication, and the router substitutes credentials
only on the OpenRouter branch. Do not apply both setups together.
