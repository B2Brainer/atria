# AGENTS.md

Environment, architecture boundaries, and verification commands for Atria.
This file is the durable, repo-tracked record (per
`specs/increment-01-project-foundation.md` §5 "Development Infrastructure");
it complements, and does not restate, this session's `CLAUDE.md`, the agent
definitions (`spec-creator`, `test-engineer`, `code-reviewer`), the
`commit`/`load-bitbucket-ssh-key` skills, or Marshal's configuration —
general development discipline, agent roles, and Git/PR workflow live there.

## Development Environment

- **Python:** 3.13, managed with `uv`. Dependencies in `pyproject.toml`,
  locked in `uv.lock`.
- **TypeScript:** under `desktop/`, Node.js 24 LTS, managed with `npm`.
  Dependencies in `desktop/package.json`, locked in
  `desktop/package-lock.json`.

## Architecture Constraints

Hexagonal architecture, established by Atria's authoritative design
(`Brainer/teoria/`, not tracked in this repository):

- `core/` — application core (`interaction/`, `records/`, `ports/`). No
  dependency on `adapters/` or external libraries beyond what the core ports
  define.
- `adapters/` — adapters implementing `core/ports/` contracts
  (`providers/`, `persistence/`, `credentials/`). May depend on `core/`,
  never the reverse.
  - `adapters/persistence/` (Increment 3): `PersistenceAdapter`, SQLite via
    SQLAlchemy, schema migrations via Alembic (`adapters/persistence/migrations/`,
    no `alembic.ini` — `PersistenceAdapter` builds an in-memory `Config` and
    runs `upgrade("head")` on construction).
  - `adapters/credentials/` (Increment 3): `MacOSCredentialAdapter`, macOS Keychain
    via `pyobjc-framework-Security` direct bindings (in-process, no
    subprocess). Targets the legacy file-based Keychain, not the Data
    Protection keychain (`kSecUseDataProtectionKeychain`): that flag requires
    a code-signed binary with a `keychain-access-groups` entitlement, which
    this prototype does not have until Increment 6 (packaging/code
    signing/notarization) — a verified, operator-approved deviation from this
    increment's originally-approved spec, recorded there. darwin-only
    (`sys_platform == 'darwin'` dependency marker); `tests/adapters/credentials/`
    skips at module level (`allow_module_level=True`) on any non-macOS runner,
    per this increment's acceptance criteria — `uv run pytest -q` must still
    show at least one non-skipped run against a real macOS Keychain as part of
    this increment's reported verification evidence (local macOS run or a
    macOS CI runner), not CI's `ubuntu-latest` alone.
  - `adapters/providers/` — reserved for Increment 4 (HTTPX-based AI provider
    adapter).
- `api/` — entry points composing `core/` and `adapters/`.
- `desktop/` — TypeScript/Electron project (renderer scaffolding reserved
  for a later increment).

Through Increment 2, `adapters/` and `api/` were empty, importable scaffolding.
Increment 3 fills in `adapters/persistence/` and `adapters/credentials/`; do
not anticipate functionality from a later increment (see the current approved
spec in `specs/`).

## Verification Commands

Run from the repository root unless noted.

| Check | Command |
|---|---|
| Python install (reproducible) | `uv sync --locked` |
| Python tests | `uv run pytest -q` |
| Python static analysis | `uv run ruff check .` |
| TypeScript install (reproducible) | `npm ci` (run inside `desktop/`) |
| TypeScript tests | `npm run test` (inside `desktop/`) |
| TypeScript static analysis | `npm run lint` (inside `desktop/`) |

These are the exact steps CI (`.github/workflows/ci.yml`) runs on every push
and pull request.

## Adding an AI Provider (Provider Integration Component)

Grounded in the actual, merged structure of `adapters/providers/` as of
Increments A/B (not a proposed abstraction, and not a plugin mechanism — the
two existing providers below are the pattern, not a scaffold to generalize
further for a hypothetical third).

1. **Add a `ProviderConfiguration`.** `api/config.py`'s `_DEFAULT_ENDPOINTS`
   gets a new `provider_id -> default endpoint` entry (and, if the provider
   needs a second endpoint the way Perplexity's live catalog does, its own
   `ATRIA_PROVIDER_<ID>_..._ENDPOINT`-style override, following
   `perplexity_models_endpoint()`'s existing convention). `credential_reference`
   is derived automatically (`config.credential_reference(provider_id)`) — it
   is never independently configurable.
2. **Implement `AIProviderPort.execute()`.** A new module under
   `adapters/providers/<provider_id>/adapter.py` implements `execute(request) ->
   InteractionResult`, matching `openai/adapter.py` or `perplexity/adapter.py`'s
   shape. Reuse `adapters/providers/_openai_compatible.py`'s
   `build_chat_completion_request`/`send_request`/`parse_chat_completion_response`/
   `require_https_or_loopback` ONLY if the new provider's wire protocol
   genuinely is the OpenAI-compatible chat-completions shape — it is shared
   because the protocol coincides, not because every provider must look like
   OpenAI's.
3. **Decide the provider's own auth-rejection vs. model-unavailable status
   interpretation.** `_openai_compatible.send_request`'s default
   `auth_rejection_statuses` treats 401/403 as "the credential was rejected."
   Perplexity's adapter overrides this (`_AUTH_REJECTION_STATUSES = {401}`,
   with 402/403/404 instead mapped to "model unavailable to this account" via
   its own `build_error_message`) because Perplexity's own API already uses
   403 for a non-auth reason. A new provider must make this same decision
   deliberately from its own API's actual documented status codes, never
   inherit the default uncritically.
4. **Source and report pricing via `CostInfo`.** OpenAI hardcodes a static
   `PRICING_PER_MILLION_TOKENS` table (its API returns no pricing data at
   all); Perplexity derives pricing from its own live, authenticated
   `PerplexityCatalogClient`. A new provider picks whichever source its own
   API actually offers, and must never fabricate a cost when no price is
   resolvable — `ExecutionMetrics.cost` stays `None` (never `Decimal("0")`),
   while `input_tokens`/`output_tokens`/`duration` are still returned whenever
   usage was actually reported. `CostInfo.source` records which pricing
   source produced the figure (e.g. a new `"<provider>_static_table"` or
   `"<provider>_catalog"` string, following the existing naming pattern).
5. **Register the adapter.** `adapters/providers/service.py`'s
   `_PROVIDER_ATTRIBUTES` maps `provider_id` to the attribute name on
   `Composition` holding the real adapter instance; `_VALIDATABLE_PROVIDERS`
   adds the `provider_id` only once `validate_credential()` has a real,
   wire-compatible path for it (never probe a provider with no real execution
   path yet — see `ProviderService.validate_credential`'s own docstring for
   why). `api/composition.py`'s `build_provider_dependencies` constructs the
   new adapter instance alongside the existing two. An unregistered
   `provider_id` must keep failing fast (a clear `KeyError`, no implicit
   fallback to another provider) before any HTTP traffic is sent — this is a
   deliberate design decision (Increment A), not an oversight to work around.
6. **If the provider exposes a model catalog**, add it to
   `adapters/providers/catalog.py`'s aggregation
   (`list_available_models`/`ModelDescriptor`) the same way Perplexity's live
   catalog is merged with OpenAI's static list — a catalog failure degrades to
   omitting that provider's entries, never raising `list_models()` as a whole.
7. **Tests.** Mirror `tests/adapters/providers/test_perplexity_adapter.py`'s
   structure (an `httpx.MockTransport`-backed unit suite covering success,
   auth-rejection vs. model-unavailable statuses, timeout, malformed/
   missing/invalid-typed usage, and unknown-pricing cases) for the new
   adapter. The real-boundary integration tests in
   `tests/api/test_provider_boundary_integration.py` already exercise the
   `Composition`/`ProviderService` wiring generically (by `provider_id`); add
   the new provider there only if its wiring introduces a genuinely new
   scenario the existing OpenAI/Perplexity cases do not already cover.

Explicitly not introduced by this guide: a provider registry driven by
dynamic discovery/plugins, a shared base-adapter class beyond
`_openai_compatible.py`'s protocol-level helpers, or any interface change to
`AIProviderPort` itself — adding the two existing providers did not require
any of these, and a third is added the same way.

## Distribution and Operations (Increment 6)

- **Packaging:** `npm run package:mac` (inside `desktop/`) builds the
  renderer/main/preload bundles, provisions a standalone `uv`-managed Python
  runtime with the project's locked dependencies installed directly into it
  (`desktop/scripts/build-python-dist.sh` — no PyInstaller or other freezing
  tool), and runs `electron-builder` to produce a `.dmg`/`.zip` under
  `desktop/dist/`. The packaged application does not require Python, `uv`, or
  Node.js to be separately installed on the target machine.
- **Signing/notarization:** macOS code signing and notarization run
  automatically when `CSC_LINK`/`CSC_KEY_PASSWORD` (signing) and
  `APPLE_ID`/`APPLE_APP_SPECIFIC_PASSWORD`/`APPLE_TEAM_ID` (notarization) are
  present as environment variables / GitHub Actions secrets; their absence
  does not fail the build — it produces an unsigned, clearly labeled
  development artifact instead (see `desktop/electron-builder.yml`,
  `desktop/scripts/notarize.cjs`).
- **Release process:** pushing a `v*` tag triggers
  `.github/workflows/release.yml` (independent of `ci.yml`'s own push/PR
  triggers), which packages the macOS artifact and publishes it to GitHub
  Releases — as a draft, labeled `-unsigned`, when signing AND notarization
  secrets are not both fully configured. Obtaining a new version is always a
  manual download-and-install from that GitHub Release; the application has
  no auto-update mechanism. Because pushing a `v*` tag injects the signing/
  notarization secrets into whatever commit that tag points at, tag creation
  for `v*` should be restricted to maintainers via a GitHub tag protection
  rule, consistent with (not a substitute for) this being process
  convention rather than a technical restriction today.
- **Local structured logging:** both the Python backend (dev default
  `logs/atria-backend.log`, repo-root-relative; packaged builds default to
  `app.getPath("userData")/logs/atria-backend.log` instead — overridable via
  `ATRIA_LOG_PATH`, with its database at `ATRIA_DB_PATH`; `api/logging_config.py`)
  and the
  Electron main process (`app.getPath("logs")/atria-main.log`, overridable
  via `ATRIA_MAIN_LOG_PATH` — a distinct name from the backend's own
  `ATRIA_LOG_PATH`, so one override cannot point both processes at the same
  file; `desktop/src/main/logger.ts`) write JSON-lines log records, rotated
  at 5 MB per file with at most 3 rotated files retained. No log record
  ever contains a secret, resolved credential, provider authentication
  header, or raw interaction content.
- **Local reinstall of the installed app (manual, no auto-update):** the
  application has no auto-update mechanism (see Release process above) — the
  official path is always a manual download-and-install from a GitHub
  Release. To instead reinstall an **unsigned, local development build**
  (e.g. to verify an unreleased increment's change against the installed
  app, rather than `npm --prefix desktop run dev`):
  1. Sync the branch/commit to build from (usually `git checkout main &&
     git pull --ff-only`).
  2. Quit the running app (`Cmd+Q`, or confirm no `Atria`/`Atria Helper`
     process remains) — the build and reinstall both fail or corrupt state
     against a running instance.
  3. `npm --prefix desktop run package:mac` — produces
     `desktop/dist/mac/Atria.app` (unsigned/unnotarized absent
     `CSC_LINK`/Apple ID secrets; see Signing/notarization above).
  4. Move the currently-installed `/Applications/Atria.app` aside rather than
     deleting it (e.g. to `~/Desktop/Atria.app.bak-<timestamp>`) — reversible
     if the new build misbehaves.
  5. Copy the new `desktop/dist/mac/Atria.app` into `/Applications/`.
  6. A build produced this way (copied locally, not downloaded) carries no
     `com.apple.quarantine` attribute, so it launches without a Gatekeeper
     prompt; if one was produced some other way and does show one, `xattr -d
     com.apple.quarantine /Applications/Atria.app` removes it (this is a
     deliberate choice to run an unsigned local build, not a substitute for
     an official signed release).
  This is a **local-only, development convenience** — it does not replace
  the Release process above, does not publish anything, and should not be
  used to distribute a build to anyone else.
- **Backup and recovery:** before applying a pending Alembic migration,
  `PersistenceAdapter` writes a consistent backup of the current database to
  a `backups/` directory alongside it, via SQLite's `VACUUM INTO` (correct
  regardless of journal mode — not a plain file copy, which can be
  inconsistent under WAL or a pending rollback journal). **Manual restore
  procedure:** stop the application, remove the live database file (default
  `atria.sqlite3`, or `ATRIA_DB_PATH`) **and any `<name>-wal`/`<name>-shm`
  (WAL mode) or `<name>-journal` (rollback-journal mode) sidecar files
  alongside it** (harmless to remove whichever are absent; leaving a stale
  one risks it being replayed against the restored file on next open),
  replace it with the
  chosen file from the `backups/` subdirectory, then restart the
  application.
