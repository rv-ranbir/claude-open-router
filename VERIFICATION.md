# Verification record

Date: 2026-08-27. Environment: Windows, Python 3.13.13.

## Original offline checks (2026-08-27)

35 tests pass with `python -m unittest discover -s tests -v`.
The suite uses real local HTTP connections and temporary upstream servers, plus a
fake subprocess client. No real provider requests or real credentials were used.

Covered behavior:

- Native request body preservation and OAuth capability forwarding.
- OpenRouter prefix removal and replacement of credentials.
- No native API key, cookie, custom secret, session header or account metadata in
  the OpenRouter request.
- Same message history forwarded across native/OpenRouter/native requests.
- Ordinary tool call/result preservation and conservative non-Claude adaptation.
- Explicit rejection of unsupported content and malformed media sources.
- SSE delivery before upstream completion, both close-delimited and chunked.
- Native quota errors preserved without automatic paid fallback.
- Redirect blocking, local nonce/Host/Origin protection and unknown-path rejection.
- Body bounds, duplicate length/auth headers, incomplete bodies, hop-header removal.
- Model list and custom picker configuration without changing the profile.
- Settings conflicts, including Windows case-insensitive environment names.
- Child cwd/argument/profile preservation, key exclusion and router shutdown.
- Parent interrupt handler does not terminate a child that handles cancellation.

An independent code review found four issues; regression tests were added and the
issues corrected: parent Ctrl+C handling, settings-name casing, malformed media
sources, and repeated capability/Connection headers.

## Skill packaging checks (2026-08-28)

The project includes a standard-library `install_skill.py` and a self-contained
skill payload under `skills/claude-open-router`.
The full suite passes 40 tests (35 router/launcher checks plus five installer tests).
Installer tests use temporary destinations only, covering self-contained execution
from another working directory, private-file exclusion, Codex/Claude profile
locations, unchanged settings, no overwrite, incomplete-bundle rejection, and cleanup after an injected write failure.
Compilation checks pass for `launch.py`, `router.py`, and `install_skill.py`.
The skill-creator metadata validator passes for the skill entrypoint. An independent
application review retrieved the correct preflight/resume commands and respected
the settings, credential, and live-verification boundaries. Its checkout-only
testing clarification and installer rollback coverage findings were addressed.

No personal skill directory was modified during verification. Installation itself
makes no provider requests and does not resolve the live preflight blocker below.

## npx skill packaging checks (2026-08-28)

The root skill entrypoint was moved to `skills/claude-open-router/SKILL.md`
because the `skills` CLI deliberately installs only `SKILL.md` for a
root-level skill and would omit sibling runtime files. Package tests enforce the
discovery layout, exact reviewed bundle, private-file exclusion, and standalone
execution of the bundled CLI installer.

Using `skills@1.5.23` against the local repository, `npx skills add ... --list`
found exactly one `claude-open-router` skill. A noninteractive `--copy`
installation into a disposable project installed all ten expected files:
the skill entrypoint, router/launcher, CLI and credential helpers, both installers,
model example, README, and verification record. The disposable directory was
removed afterward; no personal Claude or Codex skill directory was modified.
The current standard suite contains 66 tests: 65 pass and the opt-in native
Credential Manager integration test is skipped. Compilation checks pass for both
the root runtime and packaged copies, and the skill metadata validator passes.
The CLI now reports the exact release identity with
`claude-router version` before an installed command is trusted for secret-bearing
setup. The documented production command pins both `skills@1.5.23` and the
`v0.1.0` package tag, and setup explicitly begins in the intended project.
After commit `fe5df20` and tag `v0.1.0` were published, the documented
`skills@1.5.23` command and exact tagged GitHub skill path were tested again
with project scope in a disposable directory. Global scope was intentionally
omitted so verification could not modify personal Claude skills. The remote
install discovered one skill, copied the same ten expected files, and its
downloaded CLI printed `claude-open-router 0.1.0`. The disposable directory
was removed afterward. This verifies published package retrieval and copying,
not live provider behavior; the immutable release artifact's embedded verification
record predates this post-publication check.

## CLI command and credential checks (2026-08-28)

The CLI adds `setup`, `start`, `check`, and `forget-key`, plus a separate command
installer with optional Windows user PATH registration. The default test run now
has 54 tests: 53 pass and the opt-in native credential test is skipped. Running
with `CLAUDE_ROUTER_TEST_CREDENTIALS=1` passes all 54 on Windows/Python 3.14.6.
That native test uses a unique `ClaudeOpenRouter/Test/` entry containing a fake key,
then deletes it. It does not enumerate or read existing credentials.

Covered additions: native discovery behind the npm shim, nonsecret setup files,
preflight before key access, cancellation cleanup, refusal of echoed key input,
resume forwarding, no child environment mutation for saved keys, installed-command
execution from another directory, no overwrite, and semicolon PATH rejection.
Compilation and skill metadata validation pass. Independent review findings about
Windows-only test guards and PATH delimiters were fixed and re-reviewed.

After explicit installation approval, the command was installed at
`C:\Users\PC\AppData\Local\ClaudeRouter\cli`, and its `bin` directory was added
to the Windows user PATH. A shell refreshed from the machine/user PATH resolved
`claude-router` and ran `--help` successfully. Installed runtime bytes matched the
source. No router configuration file or real OpenRouter key was created by setup.
Skill installation destinations were not changed in this step.

Native discovery succeeded against the current npm-managed native executable.
Key-free preflight still stopped on the inherited `ANTHROPIC_BASE_URL` conflict.
Claude settings were left unchanged. No live subscription or OpenRouter inference
request was made; the native Credential Manager check is an OS integration test,
not provider verification.

## Confirmed settings repair (2026-08-28)

With explicit user authorization, only the `ANTHROPIC_BASE_URL` entry was removed
from `D:\Projects\.claude\settings.local.json`. All other parsed setting values
were verified unchanged. The shared parent-file impact was explicitly accepted.
Key-free preflight then passed using the discovered native Claude executable.
This supersedes the earlier blocker observations below; it is not live inference.

Interactive `claude-router setup` now offers the same narrowly scoped repair with
confirmation for each user/project settings file. It never displays setting values,
changes authentication settings or managed policy, or repairs during `start`/`check`.
Tests cover confirmed parent-file repair, refusal without confirmation, malformed
or duplicate JSON, managed-file exclusion, and concurrent changes. Windows file
replacement uses the OS API without ignoring ACL merge errors; original access
permissions are applied to temporary files before writing contents. Repair tests
are restricted to fixture paths and cannot traverse real user settings. The current
standard suite passes 61 tests, with one opt-in credential test skipped (62 total).
The installed runtime was refreshed and verified. Windows package virtualization
resolved the runtime under the Codex app's LocalCache; the command wrapper and user
PATH now point to that actual directory, with the obsolete logical PATH entry
removed. The installer now resolves created paths before writing the wrapper and
registering PATH. Installed help and key-free preflight passed. No real API key was
supplied and no live provider requests were made.

## Support and release scope

The routing client is Claude Code terminal only. Codex is an optional host for
setup instructions, not a supported routing client. Skill metadata and temporary
installation checks do not prove real agent discovery or live provider operation.
The package remains experimental, not production-ready; use the README readiness
gates before regular use. No macOS/Linux or live provider combination is certified.

## Not verified live

The initial environment could not find Claude Code. A follow-up on 2026-08-28
found the installed native executable at
`C:\nvm4w\nodejs\node_modules\@anthropic-ai\claude-code\bin\claude.exe`,
version 2.1.247. The PATH entry is an npm shim, which the launcher rejects;
use the native executable explicitly with `--claude`.

All 35 offline tests passed again on Windows with Python 3.14.6, and
`python -m py_compile launch.py router.py` passed.

Claude's own `auth status --json` command reported `loggedIn: true`,
`authMethod: claude.ai`, `apiProvider: firstParty`, and `subscriptionType: pro`.
This is local authentication status, not proof of a successful subscription
inference request. No credential file was inspected directly.

Earlier preflight with the explicit executable was blocked by `ANTHROPIC_BASE_URL` in
the inherited `D:\Projects\.claude\settings.local.json`. That settings file was
not modified at that stage; see the subsequent confirmed repair above. No OpenRouter key was present in the launcher's inspected environment,
and no model IDs have been selected. No live provider inference requests were made.
Therefore no claim is made that an actual subscription session has successfully
switched providers. Windows console cancellation is tested at the handler level,
not by injecting a real Ctrl+C into a running Claude terminal.

Still to verify with your installation:

1. Run native Claude and confirm subscription authentication in `/status`.
2. Start the launcher from a small scratch project with a real model ID and enter
   your OpenRouter key in its hidden prompt.
3. Confirm `/status` still shows the subscription login with the local base URL.
4. Send a short native request. Check it does not appear in OpenRouter Activity.
5. Select `/model or/provider/model` and confirm that exact model was accepted.
   Ask it to recall a harmless phrase from the preceding turn, and perform one
   harmless read-only tool action. Confirm the request in OpenRouter Activity.
6. Switch to `/model sonnet`, check recall again, and confirm native usage.
7. Exercise Ctrl+C and `/exit`, then resume the same session if desired.
8. Only then test a normal project, context-window behavior and subagent routing.

Use a disposable project and non-sensitive text for this check. Do not share API
keys or raw debug traces. Live API requests incur the applicable provider charges.
