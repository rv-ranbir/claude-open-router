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

Use the installed `claude-router` CLI for normal operation. If it is missing,
run this skill folder's `install_cli.py` in the user's interactive terminal once.
It offers Windows user PATH registration and invokes setup; get authorization for
installation outside the workspace and PATH changes. The user never needs to type
absolute launcher paths for everyday work. Skill installation alone does not
register the command. Read README for installation/update/rollback details.

1. Run `claude-router setup` in the intended project. It discovers native Claude
   and asks for exact OpenRouter model IDs. If discovery fails, use
   `setup --claude` with the verified executable once; never execute npm shim text.
2. For saved `ANTHROPIC_BASE_URL` conflicts, setup shows each user/project settings
   path, warns of impact on other projects, and asks before removing only that
   entry. Let the user decide per file; do not answer for them unless they explicitly
   authorized that exact change. Other values are preserved, though formatting may
   change. Managed policy, authentication settings and calling-shell overrides are
   never repaired automatically. Declining or noninteractive input stops setup.
   `start` and `check` remain read-only. Do not bypass checks, replace profiles, or
   log out of Claude.
3. Explain separate OpenRouter billing and transfer of active request context to
   OpenRouter and its serving provider. The user enters the key in setup's hidden
   terminal prompt if they choose Windows Credential Manager storage. Otherwise
   startup prompts privately or reads a locally supplied `OPENROUTER_API_KEY`.
   Never request keys in chat or place them in tool calls, arguments, plaintext
   files, or Claude settings. Use only this router's credential entry; never read
   Claude credential files or enumerate other stored credentials.
4. Confirm subscription login using Claude's own `/status` or `auth status`;
   report only login/provider/subscription fields. Run `claude-router check` from
   the intended project. It performs no key reads or inference requests.
5. In the user's terminal, run:

   ```text
   claude-router start --resume
   ```

   Select the existing Claude conversation; omit `--resume` for a new one. The
   current Claude client must exit normally before resuming through the router.
   Do not start nested interactive Claude inside an active Claude tool shell.
   Preserve cwd and `CLAUDE_CONFIG_DIR`. Installation/setup is not live verification.

`setup --save-key` replaces the saved OpenRouter key only with the user's consent.
`setup --no-save-key` selects prompt/environment mode without deleting a previous
saved key; `forget-key` explicitly deletes this router's Windows credential entry.
Same-user applications can access generic Windows credentials: stored keys are not
isolated from malicious tools. Do not claim stronger isolation.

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
