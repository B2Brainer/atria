# Increment A — Credential Portability

Status: Draft

This is a cross-cutting increment, not one of the original seven increments defined in `Brainer/teoria/atria-t0.md` §2. It is the first of a four-part, operator-approved Windows-support effort layered on top of the existing architecture (Increments B–D follow, covering persistence/runtime portability, packaging, and the release pipeline respectively). This increment's scope is limited to the credentials boundary; it does not extend to those later increments' concerns.

Agentic workflow for this increment follows the established process: spec-creator (this document) → human approval → Claude Code implementation → test-engineer verification → code-reviewer independent review → Marshal complementary review per its configured discipline (including `marshal-cpd` debate on the load-bearing decision flagged in Open Decisions) → human final approval and integration authorization (`commit` skill).

## Objective

Enable Windows as a second supported platform at the credentials boundary: add a Windows-native implementation of the existing `CredentialPort` (`core/ports/credentials.py`), select the platform-appropriate adapter at the composition root, and make the API/integration test layer actually executable (not unconditionally skipped) on non-macOS platforms — without changing the `CredentialPort` interface itself or any other established contract.

## Scope

**Included:**

- A Windows credential adapter implementing `CredentialPort`'s unchanged `get(reference) -> str` / `store(reference, secret) -> None` / `delete(reference) -> None` contract, backed by Windows Credential Manager with DPAPI-protected storage.
- Platform selection in `api/composition.py`: constructing the macOS `CredentialAdapter` on `darwin` and the new Windows adapter on `win32`, replacing the current unconditional `CredentialAdapter()` construction.
- A fake/in-memory `CredentialPort` test double, injected in place of a real OS-backed adapter wherever a test does not specifically need to exercise real OS credential storage (in particular, for the API/integration test layer on any platform where exercising the real store is undesirable or unavailable).
- Removing the blanket `sys.platform != "darwin"` module-level skip guards from `tests/adapters/credentials/conftest.py`, `tests/adapters/credentials/test_adapter.py`, `tests/api/conftest.py`, `tests/api/test_handlers.py`, `tests/api/test_main_stdout_purity.py`, `tests/api/test_log_file_credential_redaction.py`, and `tests/integration/test_end_to_end_clean_interaction.py`, replacing them with adapter-selection/injection logic so each suite runs — rather than being skipped — on Linux and Windows, using the fake `CredentialPort` where a real macOS Keychain or Windows Credential Manager is not the thing under test.
- Guarding the `os.chmod` calls in `adapters/persistence/adapter.py`'s `_restrict_file_permissions()` (and the other `os.chmod` call sites in that file, lines 48, 98, 119) so they are a no-op, or a platform-appropriate equivalent, on Windows — in scope only to the extent needed to let the API/integration test layer run end-to-end on Windows; no other persistence- or runtime-portability change is in scope (deferred to Increment B).
- A Windows CI job verifying: the new adapter's own tests, and the now-unskipped API/integration test layer, both pass on a `windows-latest` runner. No other Windows CI work (packaging, build-python-dist, release pipeline) is in scope.
- A platform-conditional entry in `pyproject.toml` for whatever dependency the approved Windows adapter design requires (see Open Decisions), mirroring the existing `pyobjc-framework-Security>=10.3,<12; sys_platform == 'darwin'` pattern.

**Excluded:**

- Any change to `core/ports/credentials.py`'s signatures.
- `api/config.py`'s `keychain_service()` naming/config scheme is Keychain-specific and out of scope here; this increment does not introduce an equivalent Windows-specific config function unless the adapter design (Open Decisions) requires one, in which case it is limited to what that design needs.
- Electron/`electron-builder` Windows packaging target, `build-python-dist`'s Windows script, `backend.ts` shutdown semantics, and the full Windows release pipeline — Increments C and D.
- Broader persistence- or runtime-portability work beyond the specific `os.chmod` guard above — Increment B.
- Any change to the macOS `CredentialAdapter`'s behavior, storage scheme, or accessibility class, beyond what is needed to introduce the platform branch in `api/composition.py`.

## Design References

- `core/ports/credentials.py` — the `CredentialPort` ABC this increment implements a second time against; unchanged.
- `adapters/credentials/adapter.py` — existing macOS `CredentialAdapter`, the sibling implementation and the pattern (module docstring documenting the `reference` mapping scheme, public/private operation split, test/production namespace separation) the new adapter follows for its own platform.
- `api/composition.py` — composition root; this increment adds the platform branch for adapter selection.
- `api/config.py:57-58` (`keychain_service()`) — existing precedent for platform-specific naming config living in `api/config.py`, not `core/`.
- Increment 3 specification (`specs/increment-03-persistence-and-credentials.md`) — established constraints this increment must preserve: no cross-platform credential-store abstraction library (e.g., `keyring`) without implementation-time justification; no subprocess spawned (directly or transitively) during `get()`/`store()`/`delete()`; no secret value ever logged, persisted in plaintext, or passed as a subprocess/command-line argument; public/private operation marking preserved; `core/` has no import dependency on `adapters/` or any credential-access library.
- `adapters/persistence/adapter.py` lines 48, 98, 119 — the `os.chmod` call sites requiring a Windows guard.
- `.github/workflows/ci.yml` — existing CI job structure (`ubuntu-latest`, `macos-latest`/`macos-14` jobs) this increment extends with a Windows job.

## Expected Behavior

1. On Windows, `Composition.__init__()` constructs a Windows-native `CredentialPort` implementation instead of the macOS `CredentialAdapter`; on macOS, behavior is unchanged. Platform selection happens once, at composition-root construction time, based on the running platform — not configurable by environment variable (consistent with how the macOS adapter is selected unconditionally today).
2. The Windows adapter's `store(reference, secret)` writes `secret` to Windows Credential Manager under a generic credential whose target name is derived from `reference` (exact mapping scheme to be fixed by the adapter's own module docstring, mirroring the macOS adapter's documented `reference` → Keychain-account mapping), protected via DPAPI. A second `store()` call for the same `reference` updates the existing credential rather than failing with a duplicate-item error (mirroring the macOS adapter's add-or-update behavior).
3. The Windows adapter's `get(reference)` returns the previously stored secret for `reference` as a UTF-8 decoded string, or raises an exception if no credential exists for `reference` — the API/integration tests must never receive a falsy/empty default on a missing or inaccessible entry.
4. The Windows adapter's `delete(reference)` removes the stored credential; a `delete()` immediately followed by `get()` for the same `reference` raises.
5. Test-suite Windows Credential Manager operations run under a target-name namespace distinct from any namespace a production build would use (mirroring the macOS adapter's test/production service-name separation), confirmed by a distinct constructor parameter or constant.
6. The fake/in-memory `CredentialPort` test double implements the full `CredentialPort` contract in memory (no OS call), is injected into the API/integration test layer in place of a real adapter wherever that layer does not specifically target real OS credential storage, and exhibits the same observable contract as the real adapters for the behaviors those tests depend on (store/get/delete round-trip, not-found/deleted-reference failure).
7. `_restrict_file_permissions()` and the other `os.chmod` call sites in `adapters/persistence/adapter.py` do not raise and do not alter file permissions in an unsupported way on Windows; on macOS/Linux, the existing POSIX permission-restriction behavior is unchanged.
8. The now-unskipped API/integration test suites execute (not skip) on Linux and Windows CI runners, using the fake `CredentialPort` double, and pass.
9. CI gains a Windows job that installs dependencies, builds the Windows-conditional credential dependency, and runs the full test suite (including the new Windows adapter's own tests against a real Windows Credential Manager, and the now-unskipped API/integration suites) on `windows-latest`.

## Acceptance Criteria

1. `api/composition.py` constructs a Windows-native `CredentialPort` implementation when running on `win32` and the existing `CredentialAdapter` when running on `darwin`, confirmed by static inspection of the composition-root platform branch.
2. `store(reference, secret)` followed by `get(reference)` on the Windows adapter returns exactly `secret`, confirmed against a real Windows Credential Manager entry.
3. A second `store()` call for an already-stored `reference` with a different secret value updates the retrievable value to the new secret (no duplicate-entry error), confirmed against a real Windows Credential Manager entry.
4. `delete(reference)` followed by `get(reference)` on the Windows adapter raises an exception.
5. `get(reference)` for a `reference` never stored, or already deleted, raises an exception rather than returning a falsy/empty/default value.
6. With the underlying Windows Credential Manager access call forced (via injected/mocked failure) to report a failure condition, each of `get()`, `store()`, and `delete()` raises (propagates) rather than swallowing the failure.
7. Test-suite Windows Credential Manager operations run under a target-name namespace distinct from the adapter's documented production default, verifiable by inspecting the configured test namespace versus the adapter's production default.
8. No test or production code path invoked by the Windows adapter's `get()`/`store()`/`delete()` writes a raw secret value to a log statement (confirmed by code review / targeted inspection).
9. A test monitors/intercepts process-creation calls for the duration of a `store()`, `get()`, and `delete()` call each on the Windows adapter and asserts none is invoked, catching a subprocess spawned transitively by the chosen access library's dependencies — mirroring Increment 3's equivalent macOS criterion.
10. The fake `CredentialPort` test double passes the same store/get/delete round-trip and not-found/deleted-reference failure behaviors (criteria 2, 4, 5 restated against the fake) when exercised directly.
11. Every test file listed in Scope (`tests/adapters/credentials/conftest.py`, `tests/adapters/credentials/test_adapter.py`, `tests/api/conftest.py`, `tests/api/test_handlers.py`, `tests/api/test_main_stdout_purity.py`, `tests/api/test_log_file_credential_redaction.py`, `tests/integration/test_end_to_end_clean_interaction.py`) no longer carries an unconditional `sys.platform != "darwin"` module-level skip; each collects and executes its test functions on a Linux CI run (confirmed by CI test-collection/execution output, not merely by source inspection).
12. The full test suite (`uv run pytest -q`) passes with zero failures on the existing `ubuntu-latest` CI job, with the API/integration layer actually executing (not skipped) against the fake `CredentialPort` double.
13. A new Windows CI job (`windows-latest` or equivalent) runs `uv run pytest -q` and reports zero failures, including the Windows adapter's real-Credential-Manager tests (criteria 2–6, 9) and the now-unskipped API/integration suites (criterion 12's equivalent on Windows).
14. On Windows, a call to `PersistenceAdapter` construction (which invokes `_restrict_file_permissions()`) does not raise due to the `os.chmod` calls at `adapters/persistence/adapter.py` lines 48, 98, 119; on macOS/Linux, the existing POSIX permission bits are still set as before (regression check).
15. `core/` has no import dependency on the Windows adapter's access library, consistent with the existing `core/`-to-`adapters/` dependency direction (confirmed by static inspection).
16. `uv run ruff check .` reports zero errors across the changed/added files.

## Verification

- **Integration Testing** (criteria 2, 3, 4, 5, 6, 9): tests exercising the Windows adapter against a real, test-scoped Windows Credential Manager namespace, run on a Windows CI runner (criterion 13) and/or a local Windows environment.
- **Unit Testing** (criteria 10, part of 2–5 restated against the fake): tests isolating the fake `CredentialPort` double's own store/get/delete/failure behavior.
- **Static Analysis** (criteria 1, 7, 8, 15, 16): inspection of the composition-root platform branch, the configured test-vs-production namespace, log statements, the `core`/`adapters` import boundary, and `ruff` output.
- **Acceptance Testing** (criteria 11, 12, 13, 14): CI execution evidence (not skip) for the previously-guarded test files on Linux, a full green `ubuntu-latest` run, a full green Windows CI run, and a Windows `PersistenceAdapter` construction check.

## Constraints

- No change to `core/ports/credentials.py`'s method signatures.
- The Windows adapter must not introduce a general-purpose cross-platform credential-store abstraction (e.g., `keyring`) as its underlying mechanism, consistent with Increment 3's established rejection of that approach — unless a specific, version-pinned, verified-in-process backend is justified at implementation time under the same standard Increment 3 applied to the macOS adapter.
- No code invoked during the Windows adapter's `get()`/`store()`/`delete()` — including transitively, through any dependency the chosen access library pulls in — spawns a subprocess or passes a secret value as a command-line argument.
- The public/private operation split pattern established in the macOS adapter (public `get`/`store`/`delete`; internal read/write/remove and low-level API wrapper operations) is followed by the Windows adapter for consistency, unless the chosen Windows API's own shape makes an equivalent split unnecessary (to be confirmed at implementation time).
- Test-scoped namespace separation (distinct target-name/account prefix from production) is mandatory for any test that touches a real Windows Credential Manager, mirroring Increment 3's Keychain namespace-separation constraint.
- The new Windows CI job is scoped to proving this increment's acceptance criteria; it must not be expanded into Windows packaging/build/release CI, which is reserved for Increments C and D.
- `adapters/persistence/adapter.py`'s Windows `os.chmod` guard must not alter its existing macOS/Linux POSIX permission-restriction behavior.
- Changes to this specification's acceptance criteria to accommodate an implementation shortfall are not permitted; deviations must be reported, not silently reconciled.

## Open Decisions (require human resolution before or during implementation)

1. **Load-bearing design decision — not yet settled, requires `marshal-cpd` per Marshal discipline rule 7.** This specification states the Windows adapter is backed by "Windows Credential Manager (DPAPI-protected storage)" per the operator-approved scope framing, but the adapter's internal API design — which concrete Win32/`.NET` interop surface implements this (e.g., direct `ctypes` bindings to `advapi32.dll`'s `CredWrite`/`CredRead`/`CredDelete`, vs. `pywin32`'s `win32cred` wrapper, vs. another in-process binding) — is an architecture/dependency decision under rule 7's trigger list (introducing a major external package/dependency; a structural adapter-layer pattern mirroring the macOS `pyobjc-framework-Security` precedent). This specification treats "DPAPI via Windows Credential Manager" as the settled external-facing behavior (what is stored, how) but explicitly does NOT treat the adapter's internal implementation mechanism as locked. Per operator instruction, this decision goes through `marshal-cpd` after this specification's human approval, before implementation of the adapter's internals begins. The acceptance criteria above are written against the adapter's observable `CredentialPort` contract and do not depend on which internal mechanism is chosen, so they do not need to change once that debate resolves — only the Constraints section's dependency note and the `pyproject.toml` entry would be finalized by that outcome.
2. **Fake `CredentialPort` double's precise failure-signaling contract is not yet fixed.** Expected Behavior item 6 and Acceptance Criterion 10 require the fake to mirror "not-found/deleted-reference raises" behavior, but the exact exception type(s) it raises (reusing the macOS adapter's `KeychainItemNotFoundError`-equivalent, a shared new exception type, or a generic `LookupError`) is left to implementation-time choice unless the operator wants a specific shared exception hierarchy introduced across adapters. Recommendation: the fake raises a plain `LookupError` (or `KeyError`) for not-found, since `CredentialPort` callers (`core/`) are not expected to catch adapter-specific exception types per the established port abstraction. Decision requested only if the operator wants a stricter contract.
3. **Whether `api/config.py` needs a Windows-equivalent naming function.** `keychain_service()` is macOS-specific in both name and default value. If the chosen Windows adapter design (Open Decision 1) needs an analogous configurable target-name prefix, a parallel `credential_manager_namespace()`-style function (or a renamed, platform-dispatching single function) may be needed in `api/config.py`. This specification treats that as a design detail dependent on Open Decision 1's outcome, not a separate requirement, and recommends resolving it once Open Decision 1's `marshal-cpd` debate concludes.

Resolving Open Decision 1 via `marshal-cpd` is required before implementation of the Windows adapter's internals begins, per Marshal discipline rule 7; Open Decisions 2 and 3 may be resolved at implementation time absent operator objection, but are flagged here for visibility.
