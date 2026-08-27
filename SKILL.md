---
name: claude-open-router
description: Use when setting up or troubleshooting manual switching between Claude subscription models and separately billed OpenRouter models in one Claude Code conversation using the local Python router. Not for changing Codex models or routing Codex requests.
---

# Claude OpenRouter

Operate the bundled standard-library router with the user's existing, unmodified
Claude Code CLI. Installing this skill does not attach a router to a running client.
Read [README.md](README.md) for setup and compatibility details; use
[VERIFICATION.md](VERIFICATION.md) to distinguish offline evidence from live results.
Paths below are relative to this skill folder, not the user's working directory.

## Host versus routed client

The router supports Claude Code terminal requests only. `--target codex` installs
these instructions in Codex so it can help the user configure Claude Code. It does
not route Codex CLI/desktop requests, switch the current Codex conversation's
provider, or give Codex access to a Claude subscription. `--target claude` also
selects only a skill directory. If asked for Codex routing, state that it is not
implemented here; do not change Codex configuration or present Claude launch
commands as a Codex integration.

## Readiness contract

Treat this package as experimental until the live checks are recorded. Installer
tests, metadata validation, auth status, and preflight are not proof of production
readiness. For a readiness report, state separately: offline evidence, live evidence
with tested versions/model IDs, and remaining blockers. Follow README's production
checklist; never promote an untested model/platform based on another model's result.
Do not turn a request to polish or install the skill into permission to change
settings, upload context, or incur provider charges.

## Setup and launch

1. Locate Python 3.10+ and the existing Claude CLI. On Windows use a native
   `claude.exe`; if PATH points to an npm shim, inspect that shim's executable
   target and pass its real path with `--claude`. Do not reinstall or modify the CLI.
2. Confirm subscription login using Claude's own `auth status` or interactive
   `/status`. Report only login/provider/subscription fields, not identity or
   credentials. Do not read credential files. Local status is not live inference.
3. From the user's intended project, run `python "<skill-folder>/launch.py"
   --claude "<native-cli>" --check`. Resolve the angle-bracket paths before use.
   If an inherited setting or environment override blocks preflight, identify its
   source without exposing values and stop for authorization. Skill installation
   does not authorize persistent settings edits, clearing overrides, logout,
   profile replacement, or bypassing preflight.
4. Ask for exact OpenRouter model IDs if unknown (without `or/`). Explain separate
   billing and that switching sends the active request's conversation/code context
   to OpenRouter and its serving provider. Do not choose a paid model silently.
   The key must be entered by the user in the launcher's hidden local terminal prompt
   or supplied locally through `OPENROUTER_API_KEY`. Never request it in chat,
   insert it in a tool call, command argument, file, settings, or transcript.
5. Give the user the resolved command to run in their interactive terminal:

   ```text
   python "<skill-folder>/launch.py" --claude "<native-cli>" --or-model "<provider/model>" -- --resume
   ```

   Use `--resume` only to continue an existing conversation; omit it for a new one.
   An existing client must exit and resume through the launcher: the skill cannot
   hot-attach. Do not start a nested interactive Claude client inside an active
   Claude tool shell. Preserve cwd and `CLAUDE_CONFIG_DIR`.

## Switching and verification

| Selection | Route |
|---|---|
| `/model sonnet` or another native name | Anthropic with existing native authentication |
| `/model or/provider/model` | OpenRouter with only its separate key |

Switch after completed turns. No automatic paid fallback. Only the first configured
OpenRouter ID gets a custom picker entry; discovery/selection of other IDs needs
live testing. Background/subagent calls follow their own model IDs.

For an authorized live check, use non-sensitive text: native phrase recall,
OpenRouter recall plus a harmless read-only tool call, then native recall again
within the same session. Confirm subscription status and OpenRouter Activity;
report actual outcomes separately from offline tests. Do not claim successful
switching from installation, preflight, or authentication status alone. Stop on
unsupported content, authentication, quota, or model-selection errors; do not
change providers or retry paid requests automatically.

## Boundaries

The launcher sets a temporary loopback base URL and random access header; it never
replaces Claude authentication with the OpenRouter key. Native bodies and OAuth
headers pass through; OpenRouter receives only its credential and allowed headers.
The key is removed from Claude's child environment. No credential-file reads,
request logging, redirects, or automatic retries. Non-Claude adaptation is limited;
context windows, thinking and tools can be incompatible. Keep these constraints
when troubleshooting; do not apply direct-OpenRouter instructions that log out
of Claude or replace its subscription authentication.
