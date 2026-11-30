"""CredentialPort contract tests — run against whichever adapter `conftest.py`'s
`adapter` fixture resolves to for the running platform (the real macOS Keychain
adapter on darwin, the real Windows Credential Manager adapter on win32, or the
in-memory fake elsewhere), so this suite executes (not skips) on every CI
platform. Adapter-internals tests specific to one platform's real adapter live
in `test_macos_adapter.py` / `test_windows_adapter.py` instead.
"""

import os
import subprocess

import pytest
from adapters.credentials.fake import FakeCredentialAdapter
from core.ports.credentials import CredentialNotFoundError


def test_store_then_get_returns_same_secret(adapter, cleanup):
    cleanup.append("ref-1")
    adapter.store("ref-1", "super-secret")

    assert adapter.get("ref-1") == "super-secret"


def test_store_twice_updates_rather_than_duplicates(adapter, cleanup):
    cleanup.append("ref-2")
    adapter.store("ref-2", "secret-a")
    adapter.store("ref-2", "secret-b")

    assert adapter.get("ref-2") == "secret-b"


def test_delete_then_get_raises(adapter, cleanup):
    cleanup.append("ref-3")
    adapter.store("ref-3", "secret")
    adapter.delete("ref-3")

    with pytest.raises(CredentialNotFoundError):
        adapter.get("ref-3")


def test_get_for_never_stored_reference_raises(adapter):
    with pytest.raises(CredentialNotFoundError):
        adapter.get("never-stored-reference")


def test_delete_for_never_stored_reference_raises(adapter):
    with pytest.raises(CredentialNotFoundError):
        adapter.delete("never-stored-reference")


def test_durability_across_adapter_recreation(adapter, service, cleanup):
    # The in-memory fake has no persistence across instances by design (it is
    # a test double, not a real store); durability is a real-adapter-only
    # property, already covered for the fake by its own construction.
    if isinstance(adapter, FakeCredentialAdapter):
        pytest.skip("FakeCredentialAdapter has no cross-instance persistence to verify")

    cleanup.append("ref-restart")

    from adapters.credentials.select import real_credential_adapter

    first = real_credential_adapter(service)
    first.store("ref-restart", "persisted-secret")
    del first

    second = real_credential_adapter(service)
    assert second.get("ref-restart") == "persisted-secret"


def test_no_subprocess_spawned_during_store_get_delete(adapter, cleanup):
    cleanup.append("ref-no-subprocess")

    from unittest.mock import patch

    with (
        patch("subprocess.Popen", side_effect=AssertionError("subprocess.Popen invoked")),
        patch("subprocess.run", side_effect=AssertionError("subprocess.run invoked")),
        # os.posix_spawn/os.posix_spawnp are POSIX-only (confirmed on a real
        # windows-latest CI run: `AttributeError: <module 'os' (frozen)> does
        # not have the attribute 'posix_spawn'`) — applied only where they
        # exist, like os.fork/os.startfile below.
        patch("os.posix_spawn", side_effect=AssertionError("os.posix_spawn invoked"))
        if hasattr(os, "posix_spawn")
        else _noop_context(),
        patch("os.posix_spawnp", side_effect=AssertionError("os.posix_spawnp invoked"))
        if hasattr(os, "posix_spawnp")
        else _noop_context(),
        patch("os.execv", side_effect=AssertionError("os.execv invoked")),
        patch("os.execve", side_effect=AssertionError("os.execve invoked")),
        patch("os.execvp", side_effect=AssertionError("os.execvp invoked")),
        patch("os.execvpe", side_effect=AssertionError("os.execvpe invoked")),
        patch("os.system", side_effect=AssertionError("os.system invoked")),
        patch("os.popen", side_effect=AssertionError("os.popen invoked")),
        # os.spawnv/os.spawnve are the primitive overloads every other
        # os.spawn*() variant (spawnl, spawnle, spawnlp, spawnvp, spawnvpe)
        # dispatches to, on BOTH posix (fork+exec-backed) and Windows
        # (CreateProcess-backed via the nt module) — patching these two
        # directly closes the entire os.spawn* family on every platform,
        # unlike patching os.fork alone (posix-only; never existed on
        # Windows, where the spawn family is implemented natively, not via
        # fork+exec).
        patch("os.spawnv", side_effect=AssertionError("os.spawnv invoked")),
        patch("os.spawnve", side_effect=AssertionError("os.spawnve invoked")),
        # os.fork itself (posix only) and os.startfile (win32 only, a direct
        # ShellExecute-style launch with no fork/exec/spawn equivalent) are
        # each applied only where they exist.
        patch("os.fork", side_effect=AssertionError("os.fork invoked"))
        if hasattr(os, "fork")
        else _noop_context(),
        patch("os.startfile", side_effect=AssertionError("os.startfile invoked"))
        if hasattr(os, "startfile")
        else _noop_context(),
    ):
        adapter.store("ref-no-subprocess", "secret")
        assert adapter.get("ref-no-subprocess") == "secret"
        adapter.delete("ref-no-subprocess")


class _noop_context:
    def __enter__(self):
        return None

    def __exit__(self, *exc_info):
        return False


def test_subprocess_patch_guard_is_effective():
    from unittest.mock import patch

    with patch("subprocess.run", side_effect=AssertionError("subprocess.run invoked")):
        with pytest.raises(AssertionError):
            subprocess.run(["true"])
