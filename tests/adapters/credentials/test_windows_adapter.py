"""Windows Credential Manager adapter internals — win32 only (the win32cred
bindings this file exercises do not exist on any other platform). Generic
`CredentialPort` contract behavior is covered platform-independently in
`test_adapter.py`.
"""

import sys
from unittest.mock import patch

import pytest

if sys.platform != "win32":
    pytest.skip(
        "exercises Windows Credential Manager-specific adapter internals (win32 only)",
        allow_module_level=True,
    )

import pywintypes
from adapters.credentials.windows_adapter import DEFAULT_NAMESPACE
from core.ports.credentials import CredentialAccessError

_ACCESS_DENIED = 5


def test_test_namespace_is_distinct_from_production_default(service):
    assert service != DEFAULT_NAMESPACE
    assert ".test." in service


def test_forced_credential_manager_failure_propagates_on_store(adapter):
    error = pywintypes.error(_ACCESS_DENIED, "CredWrite", "Access is denied.")
    with patch.object(adapter, "_cred_write", side_effect=error):
        with pytest.raises(CredentialAccessError):
            adapter.store("forced-fail", "secret")


def test_forced_credential_manager_failure_propagates_on_get(adapter):
    error = pywintypes.error(_ACCESS_DENIED, "CredRead", "Access is denied.")
    with patch.object(adapter, "_cred_read", side_effect=error):
        with pytest.raises(CredentialAccessError):
            adapter.get("forced-fail")


def test_forced_credential_manager_failure_propagates_on_delete(adapter):
    error = pywintypes.error(_ACCESS_DENIED, "CredDelete", "Access is denied.")
    with patch.object(adapter, "_cred_delete", side_effect=error):
        with pytest.raises(CredentialAccessError):
            adapter.delete("forced-fail")


def test_no_secret_value_appears_in_adapter_source():
    import pathlib

    repo_root = pathlib.Path(__file__).resolve().parents[3]
    source = (repo_root / "adapters" / "credentials" / "windows_adapter.py").read_text()
    assert "super-secret" not in source
    assert "persisted-secret" not in source
