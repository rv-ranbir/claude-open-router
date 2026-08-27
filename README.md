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
and router have passed 40 offline tests, but native subscription to OpenRouter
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

## Install setup guidance as a skill

From this repository, choose where the agent should discover the instructions.
`--target` selects the **skill directory**, not the routed client:


```powershell
python install_skill.py --target codex
python install_skill.py --target claude
```

Run either command, or both if wanted. Codex installs under
`$CODEX_HOME/skills` (default `~/.codex/skills`); Claude Code installs under
`$CLAUDE_CONFIG_DIR/skills` (default `~/.claude/skills`). Reload skills or start a
new agent session, then ask it to use `claude-open-router` to set up model switching
**in Claude Code**.
In Codex you can explicitly invoke `$claude-open-router`.

For a custom location or a portable folder to share:

```powershell
python install_skill.py --skills-dir "D:\Projects\skill-bundles"
```

The installer appends `claude-open-router` and copies only the skill instructions,
router, launcher, installer, example model file, and documentation. The result is
self-contained; it does not depend on this checkout. It needs Python 3.10+ but no
pip packages or network access to install. You can copy or zip that generated folder
and place it in another machine's skills directory.

Existing destinations are refused, never overwritten. To update, exit any router
using that installed copy, move the old skill folder outside the active skills
directory, then rerun the installer. Keep the backup until the replacement passes
preflight and your live checks. To roll back, move the replacement aside and restore
the backup to its original name. To uninstall, remove only the
installed `claude-open-router` folder. No persistent Claude settings are changed,
and keys/local model configuration are not packaged. Installation does not launch
Claude, authorize paid requests, or fix existing preflight conflicts.

The skill folder contains its own `launch.py`; use its absolute path when launching
from another project. Repository paths in the examples below refer to this checkout.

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

First run ordinary `claude` and check `/status`: it must report your Claude
subscription login, not an API key or Console billing. Exit with `/exit`.
Do not run `/logout` as part of this setup.

Then run the launcher **from the project you want to work on**. On this machine:

```powershell
python "D:\Projects\claude-open-router\launch.py" --check
```

The check makes no API requests. It checks executable availability and common
settings conflicts; it cannot prove which account/billing Claude will use.

Choose a real OpenRouter model ID from your account. For example, the documented
Claude alias `~anthropic/claude-sonnet-latest` can serve as an initial compatibility
check. It is still paid through OpenRouter, not your subscription:

```powershell
python "D:\Projects\claude-open-router\launch.py" --or-model "~anthropic/claude-sonnet-latest"
```

If `OPENROUTER_API_KEY` is not already in the launcher's environment, it asks for
the key with a hidden terminal prompt. It does not save it. The launcher removes
that environment variable from the Claude child process.

If Claude is not on PATH, add `--claude "C:\path\to\claude.exe"`. On macOS/Linux
use `python3 /path/to/launch.py ...`. The launcher also checks the native install
location under `~/.local/bin`.

Pass ordinary Claude arguments after `--`, for example to resume the conversation
you were already working on:

```powershell
python "D:\Projects\claude-open-router\launch.py" --or-model "~anthropic/claude-sonnet-latest" -- --resume
```

The router cannot attach itself to an already running Claude process. Starting
through the launcher is a one-time restart for that session; model switches after
launch are intended to happen inside that same process. No second profile or
conversation-copy mechanism is used.

## Switch during the conversation

After the assistant finishes its current turn:

```text
/model or/~anthropic/claude-sonnet-latest
/model sonnet
```

For another provider, use `/model or/` followed by its exact OpenRouter model ID.
The prefix is case-sensitive. The router does not resolve Anthropic aliases;
Claude Code normally resolves `sonnet`/`opus` before sending the request.

Repeat `--or-model` to advertise multiple IDs. Alternatively copy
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
- No global environment or Claude settings files are edited. The existing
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
| Preflight reports `ANTHROPIC_BASE_URL` or an authentication override | Identify the environment/settings source, including parent-directory settings; get approval before changing it. Do not bypass preflight or replace the profile |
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
No installation or persistent router setting needs undoing.

## Verify locally

From the repository checkout (the installed skill does not include `tests/`):

```text
python -m unittest discover -s tests -v
python -m py_compile launch.py router.py install_skill.py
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
